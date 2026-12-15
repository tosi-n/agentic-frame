"""Independent integration review: installed skill UX, observed links and durable artifacts."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from browse import snapshot
from watch import parser, run


@pytest.fixture(scope="module")
def independent_clip(tmp_path_factory):
    folder = tmp_path_factory.mktemp("independent-screen-demo")
    video = folder / "screen demo.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=green:s=480x270:r=12:d=2",
            "-f",
            "lavfi",
            "-i",
            "color=c=yellow:s=480x270:r=12:d=2",
            "-filter_complex",
            "[0:v][1:v]concat=n=2:v=1:a=0[v]",
            "-map",
            "[v]",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(video),
        ],
        check=True,
    )
    return video


@pytest.fixture
def discovery_site(independent_clip):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path == "/video.mp4?id=demo":
                body, kind, code = independent_clip.read_bytes(), "video/mp4", 200
            elif self.path == "/query-page":
                body = b'<html><title>Public query video</title><body><video src="/video.mp4?id=demo"></video><a href="/video.mp4?id=demo">Watch demo</a></body></html>'
                kind, code = "text/html", 200
            elif self.path == "/many-links":
                nav = "".join(f'<a href="/article/{i}">Related article {i}</a>' for i in range(220))
                body = f'<html><body>{nav}<video src="/video.mp4?id=demo"></video></body></html>'.encode()
                kind, code = "text/html", 200
            elif self.path == "/delayed-player":
                body = b'<html><body><h1>Loading player</h1><script>setTimeout(() => { const v=document.createElement("video"); v.src="/video.mp4?id=demo"; document.body.append(v); }, 800);</script></body></html>'
                kind, code = "text/html", 200
            else:
                body, kind, code = b"Not found", "text/plain", 404
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


def chromium():
    return os.getenv("WATCH_TEST_CHROMIUM", "/usr/bin/chromium")


def test_discovered_public_query_link_remains_usable(discovery_site, tmp_path):
    page = snapshot(discovery_site + "/query-page", chromium(), allow_private=True)
    links = [entry for entry in page["observed_links"] if entry["kind"] == "video"]
    assert links, page
    assert links[0]["url"].endswith("/video.mp4?id=demo"), "Browser discovery changed the actual video URL"
    args = parser().parse_args([links[0]["url"], "--extract-only", "--out-dir", str(tmp_path)])
    report, _ = run(args)
    assert report["status"] == "extracted", report


def test_media_links_are_not_dropped_behind_site_navigation(discovery_site):
    page = snapshot(discovery_site + "/many-links", chromium(), allow_private=True)
    assert any(entry["kind"] == "video" for entry in page["observed_links"]), page


def test_client_rendered_player_is_observed(discovery_site):
    page = snapshot(discovery_site + "/delayed-player", chromium(), allow_private=True)
    assert any(entry["kind"] == "video" for entry in page["observed_links"]), page


def test_installed_folder_works_outside_repo(independent_clip, tmp_path, monkeypatch):
    skill = Path(__file__).resolve().parents[1]
    installed = tmp_path / "installed skill"
    shutil.copytree(
        skill,
        installed,
        ignore=shutil.ignore_patterns(
            ".venv", ".pytest_cache", ".ruff_cache", "build", "*.egg-info", "__pycache__"
        ),
    )
    user_work = tmp_path / "user task"
    user_work.mkdir()
    before = hashlib.sha256(independent_clip.read_bytes()).hexdigest()
    monkeypatch.delenv("STIMULIR_API_KEY", raising=False)
    command = [
        sys.executable,
        str(installed / "scripts" / "watch.py"),
        str(independent_clip),
        "--question",
        "What changes during the demonstration?",
        "--extract-only",
        "--max-frames",
        "4",
    ]
    output = subprocess.run(command, cwd=user_work, capture_output=True, text=True, check=False)
    assert output.returncode == 0, output.stdout + output.stderr
    result = json.loads(output.stdout)
    artifact = Path(result["report"])
    assert artifact.is_relative_to(user_work / "watch-output")
    report = json.loads(artifact.read_text())
    assert report["status"] == "extracted"
    assert report["audio"]["status"] == "no-audio-stream"
    assert len(report["frames"]) == 4
    for frame in report["frames"]:
        assert (artifact.parent / frame["path"]).is_file()
    assert hashlib.sha256(independent_clip.read_bytes()).hexdigest() == before
    assert not list(artifact.parent.rglob("*.mp4"))


def test_cli_missing_input_is_reported_without_traceback(tmp_path):
    output = subprocess.run(
        [
            sys.executable,
            "scripts/watch.py",
            str(tmp_path / "missing.mp4"),
            "--extract-only",
            "--out-dir",
            str(tmp_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert output.returncode == 1
    data = json.loads(output.stdout)
    assert data["status"] == "failed"
    assert "Traceback" not in output.stderr
    report = json.loads(Path(data["report"]).read_text())
    assert report["warnings"] and not report.get("answer")


def test_plugin_versions_and_registered_skill_agree():
    skill = Path(__file__).resolve().parents[1]
    root = skill.parents[1]
    manifests = [
        json.loads((root / name / "plugin.json").read_text()) for name in [".claude-plugin", ".codex-plugin"]
    ]
    assert manifests[0] == manifests[1]
    assert all(m["skills"] == "./skills/" and "watch" in m["keywords"] for m in manifests)
    assert "name: watch" in (skill / "SKILL.md").read_text()


def test_setup_and_help_work_without_provider_credentials(monkeypatch):
    for key in ("STIMULIR_API_KEY", "WATCH_VISION_MODEL", "WATCH_TRANSCRIPTION_MODEL", "WATCH_BROWSER_MODEL"):
        monkeypatch.delenv(key, raising=False)
    for script in ("watch.py", "browse.py", "setup.py"):
        output = subprocess.run(
            [sys.executable, "scripts/" + script, "--help"], capture_output=True, text=True, check=False
        )
        assert output.returncode == 0 and "usage:" in output.stdout
    output = subprocess.run([sys.executable, "scripts/setup.py"], capture_output=True, text=True, check=False)
    assert output.returncode == 0
    assert json.loads(output.stdout)["gateway_key_bound"] is False


def test_explicit_caption_override_reports_actual_provenance(independent_clip, tmp_path, monkeypatch):
    supplied = tmp_path / "supplied.vtt"
    supplied.write_text("WEBVTT\n\n00:00.000 --> 00:02.000\nUser supplied caption\n")
    remote_track = {"kind": "automatic", "language": "de", "provenance": "original"}
    monkeypatch.setattr("watch.download.fetch_captions", lambda *a, **kw: {"caption_track": remote_track})
    monkeypatch.setattr(
        "watch.download.download_url",
        lambda *a, **kw: {
            "video_path": str(independent_clip),
            "subtitle_path": None,
            "caption_track": remote_track,
        },
    )
    args = parser().parse_args(
        [
            "https://example.com/demo.mp4",
            "--captions",
            str(supplied),
            "--extract-only",
            "--out-dir",
            str(tmp_path),
        ]
    )
    report, _ = run(args)
    assert report["status"] == "extracted"
    assert report["transcript"][0]["text"] == "User supplied caption"
    assert report["audio"]["track"]["kind"] == "user-supplied", report["audio"]


@pytest.mark.parametrize(
    "query,usable",
    [
        ("?id=public-demo", True),
        ("?token=private-value", False),
        ("?asset=unknown-route", False),
        ("#player", False),
    ],
)
def test_redacted_links_are_marked_incomplete(monkeypatch, query, usable):
    monkeypatch.setattr("browse.public_web_url", lambda _: True)
    payload = {
        "url": "https://example.com/page",
        "title": "Demo",
        "text": "Demo",
        "links": [{"kind": "video", "url": "https://example.com/video.mp4" + query, "text": ""}],
    }
    monkeypatch.setattr(
        "browse.subprocess.run", lambda *a, **kw: subprocess.CompletedProcess(a, 0, json.dumps(payload), "")
    )
    page = snapshot("https://example.com/page")
    assert page["observed_links"][0]["usable"] is usable
    assert "private-value" not in json.dumps(page)


def test_usable_observed_link_is_not_hidden_by_redacted_duplicate(monkeypatch):
    monkeypatch.setattr("browse.public_web_url", lambda _: True)
    payload = {
        "url": "https://example.com/page",
        "title": "Demo",
        "text": "Demo",
        "links": [
            {"kind": "video", "url": "https://example.com/video.mp4?tracking=old", "text": ""},
            {"kind": "a", "url": "https://example.com/video.mp4", "text": "Direct public video"},
        ],
    }
    monkeypatch.setattr(
        "browse.subprocess.run", lambda *a, **kw: subprocess.CompletedProcess(a, 0, json.dumps(payload), "")
    )
    page = snapshot("https://example.com/page")
    assert any(
        link["usable"] and link["url"] == "https://example.com/video.mp4" for link in page["observed_links"]
    )
