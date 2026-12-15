"""Independent media review: source clocks, evidence boundaries and recovery."""

import json
import subprocess
import wave

import pytest
import watch
from gateway import GatewayError, transcript_segments
from transcribe import filter_range


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *map(str, args)], check=True)


def options(source, output, *extra):
    return watch.parser().parse_args([str(source), "--out-dir", str(output), "--max-frames", "6", *extra])


@pytest.fixture
def vfr_video(tmp_path):
    path = tmp_path / "variable-rate.mp4"
    ffmpeg(
        "-f",
        "lavfi",
        "-i",
        "testsrc2=size=192x128:rate=20:duration=5",
        "-vf",
        r"select=not(mod(n\,3))+eq(n\,17)+eq(n\,29)",
        "-fps_mode",
        "vfr",
        "-c:v",
        "libx264",
        path,
    )
    return path


def test_vfr_focus_timestamps_are_decoded_source_pts(vfr_video, tmp_path):
    original = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_frames",
            "-show_entries",
            "frame=best_effort_timestamp_time",
            "-of",
            "json",
            str(vfr_video),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    pts = [float(f["best_effort_timestamp_time"]) for f in json.loads(original.stdout)["frames"]]
    report, _ = watch.run(
        options(
            vfr_video,
            tmp_path,
            "--extract-only",
            "--start",
            ".71",
            "--end",
            "4.21",
            "--timestamps",
            "1.49,3.07",
        )
    )
    assert report["status"] == "extracted"
    assert 0 < len(report["frames"]) <= 6
    actual = [f["timestamp_seconds"] for f in report["frames"]]
    assert actual == sorted(actual)
    assert all(0.71 <= value < 4.21 for value in actual)
    assert all(any(abs(value - p) < 0.00001 for p in pts) for value in actual), (actual, pts)
    cues = [f for f in report["frames"] if f["reason"] == "requested-timestamp"]
    for cue in cues:
        expected = next(p for p in pts if p >= cue["requested_timestamp_seconds"])
        assert cue["timestamp_seconds"] == pytest.approx(expected)


def test_shifted_matroska_reports_elapsed_duration(silent_clip, tmp_path):
    shifted = tmp_path / "offset.mkv"
    ffmpeg("-i", silent_clip, "-c", "copy", "-output_ts_offset", "7", shifted)
    report, _ = watch.run(options(shifted, tmp_path, "--extract-only"))
    assert report["status"] == "extracted"
    # Container timeline ends at 11, but the media is still a four-second clip.
    assert report["metadata"]["duration_seconds"] == pytest.approx(4, abs=0.1)
    assert report["range"]["end"] == pytest.approx(4, abs=0.1)
    assert report["frames"][0]["timestamp_seconds"] == pytest.approx(0, abs=0.1)


def test_caption_cues_touching_range_are_not_evidence_inside_it():
    cues = [
        {"start": 0, "end": 1, "text": "before"},
        {"start": 1.2, "end": 1.8, "text": "inside"},
        {"start": 2, "end": 3, "text": "after"},
    ]
    assert [r["text"] for r in filter_range(cues, 1, 2)] == ["inside"]


def test_outside_captions_cannot_suppress_audio_fallback(clip, tmp_path, configured):
    caption = tmp_path / "boundary.vtt"
    caption.write_text("WEBVTT\n\n00:00.000 --> 00:01.000\nbefore\n\n00:02.000 --> 00:03.000\nafter\n")

    class Transport:
        usage = []
        calls = 0

        def check_models(self, models):
            pass

        def close(self):
            pass

        def transcribe(self, path, model, **kwargs):
            self.calls += 1
            return {"text": "Actual interval audio"}

        def describe(self, *args):
            return "[00:01] visible scene"

        def chat(self, *args, **kwargs):
            return "A bounded answer"

    transport = Transport()
    report, _ = watch.run(
        options(clip, tmp_path, "--start", "1", "--end", "2", "--captions", str(caption)),
        gateway_factory=lambda: transport,
    )
    assert report["status"] == "completed"
    assert transport.calls == 1
    assert report["transcript"][0]["text"] == "Actual interval audio"


def test_asr_cannot_emit_inverted_segment_beyond_chunk_end():
    with pytest.raises(GatewayError):
        transcript_segments(
            {"text": "beyond", "segments": [{"start": 5.2, "end": 5.4, "text": "beyond"}]}, 100, 5
        )


def test_audio_chunk_failure_keeps_next_chunk_offset_and_cleans_files(clip, tmp_path, monkeypatch):
    monkeypatch.setattr(watch, "AUDIO_CHUNK_SECONDS", 2)
    calls = []

    class Speech:
        def transcribe(self, path, model, **kwargs):
            with wave.open(str(path)) as audio:
                calls.append(audio.getnframes() / audio.getframerate())
                assert audio.getframerate() == 16000 and audio.getnchannels() == 1
            if len(calls) == 1:
                raise GatewayError("controlled worker outage")
            return {"text": "Last second only"}

    rows, gaps, precision = watch.audio_transcript(Speech(), "speech", clip, tmp_path, 1, 4, "auto")
    assert calls == pytest.approx([2, 1], abs=0.03)
    assert rows == [{"start": 3, "end": 4, "text": "Last second only"}]
    assert gaps[0]["start"] == 1 and gaps[0]["end"] == 3
    assert precision == ["chunk"]
    assert not list(tmp_path.glob("audio-*.wav"))


def test_final_failure_preserves_source_and_evidence(silent_clip, tmp_path, configured):
    before = silent_clip.read_bytes()

    class Transport:
        usage = [{"model": "vision", "total_tokens": 42}]
        closed = False

        def check_models(self, models):
            pass

        def describe(self, *args):
            return "Visible red and blue frames."

        def chat(self, *args, **kwargs):
            raise GatewayError("controlled final synthesis failure")

        def close(self):
            self.closed = True

    transport = Transport()
    report, directory = watch.run(options(silent_clip, tmp_path), gateway_factory=lambda: transport)
    assert report["status"] == "failed"
    assert report.get("answer") is None
    assert transport.closed
    assert silent_clip.read_bytes() == before
    saved = json.loads((directory / "report.json").read_text())
    assert saved["visual_notes"][0]["text"] == "Visible red and blue frames."
    assert saved["usage"][0]["total_tokens"] == 42
    assert all((directory / frame["path"]).is_file() for frame in saved["frames"])


def test_corrupt_video_still_writes_failed_report(tmp_path):
    source = tmp_path / "bad.mp4"
    source.write_bytes(b"not a video")
    report, directory = watch.run(options(source, tmp_path, "--extract-only"))
    assert report["status"] == "failed" and not report["frames"]
    assert "ffprobe" in report["warnings"][0]
    assert (directory / "report.json").is_file()


def test_cue_budget_and_out_of_range_do_not_exceed_cap(silent_clip, tmp_path):
    report, _ = watch.run(
        options(
            silent_clip,
            tmp_path,
            "--extract-only",
            "--timestamps",
            "0,.25,.5,99",
            "--start",
            ".1",
            "--end",
            "3",
        )
    )
    assert report["status"] == "extracted"
    assert len(report["frames"]) <= 6
    assert all(0.1 <= f["timestamp_seconds"] < 3 for f in report["frames"])
    assert any("outside" in warning for warning in report["warnings"])


def test_multistream_metadata_matches_decoded_video(tmp_path):
    source = tmp_path / "two-video-streams.mp4"
    ffmpeg(
        "-f",
        "lavfi",
        "-i",
        "color=c=red:s=160x128:r=10:d=2",
        "-f",
        "lavfi",
        "-i",
        "color=c=blue:s=320x240:r=10:d=4",
        "-map",
        "0:v",
        "-map",
        "1:v",
        "-c:v",
        "libx264",
        "-disposition:v:0",
        "0",
        "-disposition:v:1",
        "default",
        source,
    )
    report, _ = watch.run(options(source, tmp_path, "--extract-only"))
    assert report["status"] == "extracted"
    actual = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "stream=width,height",
            "-of",
            "json",
            report["frames"][0]["path"],
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    dimensions = json.loads(actual.stdout)["streams"][0]
    assert dimensions["width"] == report["metadata"]["width"]
    assert dimensions["height"] == report["metadata"]["height"]


def test_pinned_frames_do_not_duplicate_timestamps_past_end(vfr_video, tmp_path):
    report, _ = watch.run(
        options(
            vfr_video, tmp_path, "--extract-only", "--start", "4.64", "--end", "4.8", "--timestamps", "4.79"
        )
    )
    assert report["status"] == "extracted"
    assert all(4.64 <= f["timestamp_seconds"] < 4.8 for f in report["frames"])
    assert any("no decodable" in warning for warning in report["warnings"])


def test_missing_asr_model_is_explicit_partial(clip, tmp_path, monkeypatch, configured):
    monkeypatch.delenv("WATCH_TRANSCRIPTION_MODEL")

    class Transport:
        usage = []

        def check_models(self, models):
            pass

        def close(self):
            pass

        def describe(self, *args):
            return "[00:00] video observed"

        def chat(self, model, system, content, **kwargs):
            payload = json.loads(content)
            assert payload["gaps"][0]["kind"] == "audio"
            assert "WATCH_TRANSCRIPTION_MODEL" in payload["gaps"][0]["error"]
            return "Visual evidence only; no audio transcript available."

    report, _ = watch.run(options(clip, tmp_path), gateway_factory=Transport)
    assert report["status"] == "partial"
    assert report["audio"]["status"] == "unavailable"
    assert report["transcript"] == []


def test_all_visual_batches_failed_can_answer_from_caption_with_gap(silent_clip, tmp_path, configured):
    caption = tmp_path / "local.vtt"
    caption.write_text("WEBVTT\n\n00:00.000 --> 00:02.000\nSpoken evidence\n")

    class Transport:
        usage = []

        def check_models(self, models):
            pass

        def close(self):
            pass

        def describe(self, *args):
            raise GatewayError("controlled vision outage")

        def chat(self, model, system, content, **kwargs):
            payload = json.loads(content)
            assert payload["visual_notes"] == []
            assert payload["gaps"][0]["kind"] == "visual"
            assert "Spoken evidence" in payload["transcript"]
            return "Based only on the supplied captions."

    report, _ = watch.run(
        options(silent_clip, tmp_path, "--captions", str(caption)), gateway_factory=Transport
    )
    assert report["status"] == "partial"
    assert report["answer"] == "Based only on the supplied captions."


def test_silence_output_not_reported_as_confirmed_silence(clip, tmp_path, configured):
    class Transport:
        usage = []

        def check_models(self, models):
            pass

        def close(self):
            pass

        def transcribe(self, *args, **kwargs):
            return {"text": ""}

        def describe(self, *args):
            return "[00:00] visible content"

        def chat(self, *args, **kwargs):
            return "No speech was returned by the transcription model."

    report, _ = watch.run(options(clip, tmp_path), gateway_factory=Transport)
    assert report["status"] == "completed"
    assert report["audio"]["status"] == "no-speech-returned"
    assert report["transcript"] == []


@pytest.mark.parametrize("container", ["ts", "mkv"])
def test_shifted_container_with_audio_keeps_four_second_elapsed_timeline(clip, tmp_path, container):
    source = tmp_path / ("shifted." + container)
    ffmpeg("-i", clip, "-c", "copy", "-output_ts_offset", "7", source)
    report, _ = watch.run(options(source, tmp_path, "--extract-only"))
    assert report["status"] == "extracted"
    assert report["metadata"]["duration_seconds"] == pytest.approx(4, abs=0.2)
    assert all(-0.05 <= f["timestamp_seconds"] <= 4 for f in report["frames"])


def test_transcript_partitioning_preserves_every_character():
    original = "[00:00] " + ("text " * 12000)
    assert "".join(watch.evidence_parts(original)) == original
    assert all(len(part) <= watch.EVIDENCE_CHARS for part in watch.evidence_parts(original))
    with pytest.raises(GatewayError, match="budget"):
        watch.evidence_parts("x" * 240001)


def test_report_does_not_claim_success_when_all_evidence_unusable(silent_clip, tmp_path, configured):
    class Transport:
        usage = []

        def check_models(self, models):
            pass

        def close(self):
            pass

        def describe(self, *args):
            raise GatewayError("controlled visual failure")

        def chat(self, *args, **kwargs):
            pytest.fail("No final synthesis request should occur without evidence")

    report, directory = watch.run(options(silent_clip, tmp_path), gateway_factory=Transport)
    assert report["status"] == "failed"
    assert report.get("answer") is None
    assert any("No usable" in message for message in report["warnings"])
    assert (directory / "report.md").is_file()


def test_audio_tail_after_video_stream_is_not_silently_omitted(tmp_path, configured):
    source = tmp_path / "audio-tail.mp4"
    ffmpeg(
        "-f",
        "lavfi",
        "-i",
        "color=c=green:s=160x128:r=10:d=2",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=330:sample_rate=16000:duration=4",
        "-map",
        "0:v",
        "-map",
        "1:a",
        "-c:v",
        "libx264",
        "-c:a",
        "aac",
        source,
    )
    uploaded_durations = []

    class Transport:
        usage = []

        def check_models(self, models):
            pass

        def close(self):
            pass

        def transcribe(self, path, model, **kwargs):
            with wave.open(str(path)) as wav:
                uploaded_durations.append(wav.getnframes() / wav.getframerate())
            return {"text": "Transcript includes the audio tail."}

        def describe(self, *args):
            return "[00:00] green screen"

        def chat(self, *args, **kwargs):
            return "An evidence-based answer."

    report, _ = watch.run(options(source, tmp_path), gateway_factory=Transport)
    assert report["status"] == "completed"
    assert report["range"]["end"] == pytest.approx(4, abs=0.05)
    assert sum(uploaded_durations) == pytest.approx(4, abs=0.05)


def test_interval_wholly_in_audio_tail_has_transcript_and_explicit_visual_limit(tmp_path, configured):
    source = tmp_path / "tail-only.mp4"
    ffmpeg(
        "-f",
        "lavfi",
        "-i",
        "color=c=green:s=160x128:r=10:d=2",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=330:sample_rate=16000:duration=4",
        "-map",
        "0:v",
        "-map",
        "1:a",
        "-c:v",
        "libx264",
        "-c:a",
        "aac",
        source,
    )
    uploads = []

    class Transport:
        usage = []

        def check_models(self, models):
            pass

        def close(self):
            pass

        def transcribe(self, path, model, **kwargs):
            with wave.open(str(path)) as wav:
                uploads.append(wav.getnframes() / wav.getframerate())
            return {"text": "Last second of audio."}

        def describe(self, *args):
            pytest.fail("There is no video frame in the selected audio-tail interval")

        def chat(self, model, system, content, **kwargs):
            evidence = json.loads(content)
            assert evidence["visual_notes"] == []
            assert evidence["warnings"]
            assert "Last second of audio." in evidence["transcript"]
            return "Spoken content only; selected interval has no video frames."

    report, _ = watch.run(options(source, tmp_path, "--start", "3", "--end", "4"), gateway_factory=Transport)
    assert report["status"] == "completed"
    assert report["frames"] == [] and report["warnings"]
    assert report["transcript"][0]["start"] == 3
    assert report["transcript"][0]["end"] == 4
    assert uploads == pytest.approx([1], abs=0.05)
