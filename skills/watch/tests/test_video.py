import json
import subprocess
from pathlib import Path

import pytest
import watch
from transcribe import parse_vtt


def args(source, tmp_path, *extra):
    return watch.parser().parse_args([str(source), "--out-dir", str(tmp_path), "--max-frames", "4", *extra])


def test_real_frames_cover_color_changes(silent_clip, tmp_path):
    report, directory = watch.run(args(silent_clip, tmp_path, "--extract-only"))
    assert report["status"] == "extracted"
    assert report["audio"]["status"] == "no-audio-stream"
    assert len(report["frames"]) == 4
    assert [f["timestamp_seconds"] for f in report["frames"]] == [0, 1, 2, 3]
    pixels = []
    for frame in report["frames"]:
        output = subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                frame["path"],
                "-vf",
                "scale=1:1",
                "-f",
                "rawvideo",
                "-pix_fmt",
                "rgb24",
                "-",
            ],
            capture_output=True,
            check=True,
        ).stdout
        pixels.append(tuple(output[:3]))
    assert all(p[0] > p[2] + 150 for p in pixels[:2])
    assert all(p[2] > p[0] + 150 for p in pixels[2:])
    saved = json.loads((directory / "report.json").read_text())
    assert all(not Path(f["path"]).is_absolute() for f in saved["frames"])


def test_focused_range_and_pinned_cue(clip, tmp_path):
    report, _ = watch.run(
        args(clip, tmp_path, "--extract-only", "--start", "1", "--end", "3", "--timestamps", "2.2")
    )
    assert report["status"] == "extracted"
    assert len(report["frames"]) <= 4
    assert all(1 <= f["timestamp_seconds"] < 3 for f in report["frames"])
    cue = next(f for f in report["frames"] if f["reason"] == "requested-timestamp")
    assert cue["requested_timestamp_seconds"] == 2.2
    assert 2.2 <= cue["timestamp_seconds"] <= 2.3


def test_end_to_end_stimulir_with_real_media(clip, tmp_path, configured, services):
    _, requests, _ = services
    report, directory = watch.run(args(clip, tmp_path))
    assert report["status"] == "completed", report
    assert report["audio"]["timing"] == ["chunk"]
    assert report["transcript"][0]["start"] == 0
    assert report["answer"]
    assert len(report["usage"]) == 2
    audio = next(r for r in requests if r["path"].endswith("transcriptions"))
    assert b"RIFF" in audio["body"]
    chats = [json.loads(r["body"]) for r in requests if r["path"].endswith("completions")]
    assert len(chats) == 2
    images = [i for i in chats[0]["messages"][1]["content"] if i["type"] == "image_url"]
    assert len(images) == 4 and all(
        i["image_url"]["url"].startswith("data:image/jpeg;base64,") for i in images
    )
    assert not list(directory.rglob("*.wav")) and not list(directory.rglob("*.mp4"))


def test_audio_failure_is_partial_visual_answer(clip, tmp_path, configured, services):
    services[2]["audio_status"] = 503
    report, directory = watch.run(args(clip, tmp_path))
    assert report["status"] == "partial"
    assert report["gaps"][0]["kind"] == "audio"
    assert report["answer"] and "HTTP 503" in (directory / "report.md").read_text()


def test_inference_failure_keeps_evidence(clip, tmp_path, configured, services):
    services[2]["empty"] = True
    report, directory = watch.run(args(clip, tmp_path))
    assert report["status"] == "failed"
    assert not report.get("answer")
    assert len(list((directory / "frames").glob("*.jpg"))) == 4
    assert (directory / "transcript.json").is_file()


def test_local_captions_skip_asr(clip, tmp_path, configured, services):
    caption = tmp_path / "captions.vtt"
    caption.write_text(
        "WEBVTT\n\n00:00.000 --> 00:01.000\nHello world\n\n00:02.000 --> 00:03.000\nHello world\n"
    )
    report, _ = watch.run(args(clip, tmp_path, "--captions", str(caption)))
    assert report["status"] == "completed"
    assert report["audio"]["status"] == "captions"
    assert len(report["transcript"]) == 2  # repeated speech is not deleted
    assert not any(r["path"].endswith("transcriptions") for r in services[1])


@pytest.mark.parametrize(
    "flag,value",
    [
        ("--max-frames", "0"),
        ("--max-frames", "65"),
        ("--resolution", "99999"),
        ("--start", "nan"),
        ("--end", "0"),
    ],
)
def test_invalid_controls_fail_before_work(clip, tmp_path, flag, value):
    with pytest.raises(SystemExit):
        watch.run(args(clip, tmp_path, "--extract-only", flag, value))


def test_caption_parser_preserves_gaps_and_repeated_speech(tmp_path):
    p = tmp_path / "test.vtt"
    p.write_text("WEBVTT\n\n00:00.000 --> 00:01.000\nA &amp; B\n\n00:05.000 --> 00:06.000\nA &amp; B\n")
    assert [r["text"] for r in parse_vtt(str(p))] == ["A & B", "A & B"]


def test_nonzero_pts(silent_clip, tmp_path):
    shifted = tmp_path / "shifted.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-i",
            str(silent_clip),
            "-c",
            "copy",
            "-output_ts_offset",
            "7",
            str(shifted),
        ],
        check=True,
    )
    report, _ = watch.run(args(shifted, tmp_path, "--extract-only"))
    assert report["status"] == "extracted"
    assert report["metadata"]["duration_seconds"] == 4
    assert report["frames"][0]["timestamp_seconds"] == 0


def test_local_hls_disallowed(tmp_path):
    media = tmp_path / "pretend.mp4"
    media.write_text(
        "#EXTM3U\n#EXT-X-TARGETDURATION:4\n#EXTINF:4,\nhttp://127.0.0.1:1/secrets\n#EXT-X-ENDLIST\n"
    )
    report, _ = watch.run(args(media, tmp_path, "--extract-only"))
    assert report["status"] == "failed"
    assert not report["frames"]
