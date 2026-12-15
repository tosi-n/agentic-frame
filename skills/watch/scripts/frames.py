"""Bounded frame sampling adapted from claude-video; see LICENSE.upstream."""

from __future__ import annotations

import json
import math
import re
import shutil
from fractions import Fraction
from functools import lru_cache
from pathlib import Path

from runtime import INPUT_ARGS, diagnostic, run_text

MAX_FPS = 2.0
MAX_READ_DIMENSION = 1536
SHOWINFO_TS_RE = re.compile(r"pts_time:([^\s]+)")


def _scale_filter(resolution: int) -> str:
    return (
        f"scale=w='min({resolution},iw)':h='min({MAX_READ_DIMENSION},ih)':"
        "force_original_aspect_ratio=decrease:force_divisible_by=2"
    )


def parse_time(value: str | float | int | None) -> float | None:
    """Parse a finite non-negative SS, MM:SS, or HH:MM:SS time."""
    if value is None or str(value).strip() == "":
        return None
    try:
        parts = str(value).strip().split(":")
        if len(parts) > 3:
            raise ValueError()
        numbers = [float(part) for part in parts]
        if any(not math.isfinite(n) or n < 0 for n in numbers):
            raise ValueError()
        if len(parts) > 1 and (any(n >= 60 for n in numbers[1:]) or any(n != int(n) for n in numbers[:-1])):
            raise ValueError()
        return sum(n * 60**i for i, n in enumerate(reversed(numbers)))
    except ValueError:
        raise SystemExit("Invalid time; expected finite non-negative SS, MM:SS, or HH:MM:SS.") from None


def format_time(seconds: float) -> str:
    total = int(round(seconds))
    hours, rem = divmod(total, 3600)
    minutes, sec = divmod(rem, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{sec:02d}"
    return f"{minutes:02d}:{sec:02d}"


def get_metadata(video_path: str) -> dict:
    result = run_text(
        [
            "ffprobe",
            "-v",
            "error",
            *INPUT_ARGS,
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(Path(video_path).resolve()),
        ],
        timeout=30,
    )
    if result.returncode != 0:
        raise SystemExit(f"ffprobe failed: {diagnostic(result.stderr)}")
    try:
        data = json.loads(result.stdout)
        streams, fmt = data["streams"], data.get("format", {})
        if not isinstance(streams, list) or not streams:
            raise ValueError()
        videos = [
            stream
            for stream in streams
            if stream.get("codec_type") == "video" and not stream.get("disposition", {}).get("attached_pic")
        ]
        video = next(
            (stream for stream in videos if stream.get("disposition", {}).get("default")),
            videos[0] if videos else {},
        )
        audio = next((stream for stream in streams if stream.get("codec_type") == "audio"), {})
        origin = float(fmt.get("start_time") or 0)
        if not math.isfinite(origin):
            raise ValueError()

        def stream_end(stream):
            if not stream:
                return 0.0
            beginning = float(stream.get("start_time") or origin)
            if stream.get("duration") not in (None, "N/A"):
                elapsed = float(stream["duration"])
                if elapsed <= 0:
                    raise ValueError()
                end = beginning - origin + elapsed
            elif "matroska" in fmt.get("format_name", "") or "webm" in fmt.get("format_name", ""):
                # Matroska duration/tag DURATION is the ending timestamp, including its initial PTS.
                tag = stream.get("tags", {}).get("DURATION")
                end_stamp = (
                    sum(float(part) * 60**i for i, part in enumerate(reversed(tag.split(":"))))
                    if tag
                    else float(fmt["duration"])
                )
                end = end_stamp - origin
            else:
                # MPEG-TS and other demuxers report elapsed container duration.
                end = float(fmt.get("duration"))
            if not math.isfinite(beginning) or not math.isfinite(end) or end <= 0:
                raise ValueError()
            return end

        video_end, audio_end = stream_end(video), stream_end(audio)
        duration = max(video_end, audio_end)
        if duration <= 0:
            raise ValueError()
        return {
            "duration_seconds": duration,
            "video_stream_index": video.get("index"),
            "video_start_seconds": float(video.get("start_time") or origin) - origin,
            "video_end_seconds": video_end,
            "audio_end_seconds": audio_end,
            "source_start_seconds": origin,
            "width": video.get("width"),
            "height": video.get("height"),
            "codec": video.get("codec_name"),
            "size_bytes": int(fmt.get("size") or 0),
            "has_audio": bool(audio),
            "has_video": bool(video),
        }
    except (ValueError, TypeError, KeyError, AttributeError):
        raise SystemExit(
            f"ffprobe returned invalid metadata, streams, or duration: {diagnostic(result.stderr)}"
        ) from None


@lru_cache(maxsize=8)
def _sync_option(executable: str) -> tuple[str, str]:
    result = run_text([executable, "-hide_banner", "-h", "full"], timeout=30)
    if result.returncode == 0:
        help_text = result.stdout + result.stderr
        # FFmpeg 9 lists options with stream specifiers, e.g. "-fps_mode[:<stream_spec>]".
        if re.search(r"(?m)^\s*-fps_mode\b", help_text):
            return "-fps_mode", "vfr"
        if re.search(r"(?m)^\s*-vsync\b", help_text):
            return "-vsync", "vfr"
    raise SystemExit(
        f"{executable} did not advertise -fps_mode or -vsync; check the FFmpeg installation. {diagnostic(result.stderr)}"
    )


def sync_args() -> tuple[str, str]:
    return _sync_option(shutil.which("ffmpeg") or "ffmpeg")


def validate_controls(resolution, max_frames, start_seconds, end_seconds, fps=None):
    if not isinstance(resolution, int) or not 128 <= resolution <= 1536:
        raise SystemExit("--resolution must be an integer of between 128 and 1536 pixels")
    if max_frames is not None and (not isinstance(max_frames, int) or not 1 <= max_frames <= 64):
        raise SystemExit("--max-frames must be an integer between 1 and 64")
    start, end = parse_time(start_seconds) or 0.0, parse_time(end_seconds)
    if end is not None and end <= start:
        raise SystemExit("--end must be greater than --start")
    if fps is not None and (not math.isfinite(fps) or fps <= 0):
        raise SystemExit("--fps must be finite and greater than zero")


def _emitted_frames(files, stderr, offset, reason):
    try:
        # pts_time is rounded by FFmpeg's %g formatter. Integer PTS + rational time base
        # retains the actual source clock, including VFR and long-running recordings.
        base = re.search(r"config in time_base:\s*(\d+/\d+)", stderr)
        if not base:
            raise ValueError()
        stamps = [
            float(int(pts) * Fraction(base.group(1)))
            for pts in re.findall(r"n:\s*\d+\s+pts:\s*(-?\d+)", stderr)
        ]
        # FFmpeg may log an extra filtered frame before an output cap stops it.
        if len(stamps) < len(files) or any(not math.isfinite(t) for t in stamps):
            raise ValueError()
        if any(b < a for a, b in zip(stamps, stamps[1:])):
            raise ValueError()
    except ValueError:
        raise SystemExit(
            "ffmpeg output is missing valid frame timestamps; refusing to mislabel images."
        ) from None
    return [
        {"index": i, "timestamp_seconds": round(offset + stamps[i], 6), "path": str(path), "reason": reason}
        for i, path in enumerate(files)
    ]


def extract(
    video_path: str,
    out_dir: Path,
    fps: float,
    resolution: int = 512,
    max_frames: int = 24,
    start_seconds: float | None = None,
    end_seconds: float | None = None,
) -> list[dict]:
    validate_controls(resolution, max_frames, start_seconds, end_seconds, fps)
    metadata = get_metadata(video_path)
    duration = metadata["video_end_seconds"]
    start = start_seconds or 0.0
    end = min(duration, end_seconds) if end_seconds is not None else duration
    if end <= start:
        raise SystemExit("Requested range is outside the video duration")
    rate = min(fps, MAX_FPS, max_frames / (end - start))
    out_dir.mkdir(parents=True, exist_ok=True)
    for existing in out_dir.glob("frame_*.jpg"):
        existing.unlink()
    # Preserve the source clock through seeking; select the first real frame per bucket.
    vf = (
        f"select='gte(t,{start:.9f})*lt(t,{end:.9f})*(isnan(prev_selected_t)+"
        f"gt(floor((t-{start:.9f})*{rate:.17g}),floor((prev_selected_t-{start:.9f})*{rate:.17g})))',"
        f"{_scale_filter(resolution)},showinfo"
    )
    result = run_text(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "info",
            "-y",
            "-copyts",
            "-start_at_zero",
            "-ss",
            f"{start:.6f}",
            "-to",
            f"{end:.6f}",
            *INPUT_ARGS,
            "-i",
            str(Path(video_path).resolve()),
            "-map",
            f"0:{metadata['video_stream_index']}",
            "-vf",
            vf,
            *sync_args(),
            "-frames:v",
            str(max_frames),
            "-q:v",
            "4",
            str(out_dir / "frame_%04d.jpg"),
        ]
    )
    if result.returncode != 0:
        raise SystemExit(f"ffmpeg frame extraction failed: {diagnostic(result.stderr)}")
    files = sorted(out_dir.glob("frame_*.jpg"))
    if not files:
        raise SystemExit("ffmpeg produced no video frames in the requested range")
    return _emitted_frames(files, result.stderr, 0, "uniform")


def _even_indices(count: int, n: int) -> list[int]:
    """Indices of ``n`` evenly-spaced items out of ``count`` (first + last kept).

    ``n >= count`` returns every index; ``n == 1`` returns just the first.
    """
    if n >= count:
        return list(range(count))
    if n <= 1:
        return [0]
    return [round(i * (count - 1) / (n - 1)) for i in range(n)]


def parse_timestamps(value: str | None) -> list[float]:
    """Parse a comma-separated list of times (SS, MM:SS, HH:MM:SS) into a
    sorted, de-duplicated list of seconds. Empty/blank tokens are skipped;
    an unparseable token raises (via :func:`parse_time`)."""
    if not value:
        return []
    out: list[float] = []
    for token in value.split(","):
        token = token.strip()
        if not token:
            continue
        seconds = parse_time(token)
        if seconds is not None:
            out.append(float(seconds))
    return sorted(set(out))


def merge_frames(primary: list[dict], pinned: list[dict]) -> list[dict]:
    """Combine two frame lists into one chronological list and reindex 0..n-1.

    ``pinned`` frames (transcript cues) are never dropped — this is a plain
    union, so the cap is enforced upstream by reserving budget for the cues.
    """
    merged = sorted([*primary, *pinned], key=lambda f: f["timestamp_seconds"])
    for i, frame in enumerate(merged):
        frame["index"] = i
    return merged


def extract_at_timestamps(
    video_path: str,
    out_dir: Path,
    timestamps: list[float],
    resolution: int = 512,
    max_frames: int | None = None,
    start_seconds: float | None = None,
    end_seconds: float | None = None,
) -> tuple[list[dict], dict]:
    """Grab exactly one frame at each requested timestamp (transcript cues).

    Timestamps are absolute source seconds. Any falling outside an active
    ``[start, end]`` focus window are dropped. Files use a ``cue_*.jpg`` prefix
    so they sit alongside detail-engine ``frame_*.jpg`` output without either
    clobbering the other. When more cues than ``max_frames`` survive, they are
    even-sampled (first + last kept) before extraction.
    """
    validate_controls(resolution, max_frames, start_seconds, end_seconds)
    if shutil.which("ffmpeg") is None:
        raise SystemExit("ffmpeg is not installed. Install with: brew install ffmpeg")

    out_dir.mkdir(parents=True, exist_ok=True)
    for existing in out_dir.glob("cue_*.jpg"):
        existing.unlink()

    metadata = get_metadata(video_path)
    lo = start_seconds or 0.0
    hi = end_seconds if end_seconds is not None else float("inf")
    requested = sorted(set(parse_time(t) for t in timestamps))
    in_window = [t for t in requested if lo <= t < hi]
    dropped = len(requested) - len(in_window)

    if max_frames is not None and len(in_window) > max_frames:
        points = [in_window[i] for i in _even_indices(len(in_window), max_frames)]
    else:
        points = in_window

    out: list[dict] = []
    for t in points:
        path = out_dir / f"cue_{len(out):04d}.jpg"
        cmd = [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "info",
            "-y",
            "-copyts",
            "-start_at_zero",
            "-ss",
            f"{t:.6f}",
            *INPUT_ARGS,
            "-i",
            str(Path(video_path).resolve()),
            "-map",
            f"0:{metadata['video_stream_index']}",
            "-frames:v",
            "1",
            "-vf",
            f"select=gte(t\\,{t:.9f}),{_scale_filter(resolution)},showinfo",
            *sync_args(),
            "-q:v",
            "4",
            str(path),
        ]
        result = run_text(cmd)
        if result.returncode != 0:
            raise SystemExit(f"ffmpeg cue extraction failed: {diagnostic(result.stderr)}")
        if path.exists():
            frame = _emitted_frames([path], result.stderr, 0, "requested-timestamp")[0]
            frame["requested_timestamp_seconds"] = t
            frame["index"] = len(out)
            if frame["timestamp_seconds"] < hi:
                out.append(frame)
            else:
                path.unlink()

    meta = {
        "engine": "timestamps",
        "candidate_count": len(requested),
        "selected_count": len(out),
        "dropped_out_of_window": dropped,
        "fallback": False,
    }
    return out, meta
