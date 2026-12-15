import json
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest


@pytest.fixture(scope="session")
def clip(tmp_path_factory):
    directory = tmp_path_factory.mktemp("media")
    path = directory / "cuts.mp4"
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
            "color=c=red:s=320x240:r=10:d=2",
            "-f",
            "lavfi",
            "-i",
            "color=c=blue:s=320x240:r=10:d=2",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:sample_rate=16000:duration=4",
            "-filter_complex",
            "[0:v][1:v]concat=n=2:v=1:a=0[v]",
            "-map",
            "[v]",
            "-map",
            "2:a",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            str(path),
        ],
        check=True,
    )
    return path


@pytest.fixture(scope="session")
def silent_clip(clip):
    path = clip.with_name("silent.mp4")
    subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(clip),
            "-an",
            "-c:v",
            "copy",
            str(path),
        ],
        check=True,
    )
    return path


@pytest.fixture
def configured(monkeypatch):
    monkeypatch.setenv("STIMULIR_API_KEY", "test-workspace-key-never-send-to-browser")
    monkeypatch.setenv("STIMULIR_PROJECT_ID", "test-project")
    monkeypatch.setenv("WATCH_VISION_MODEL", "test/vision")
    monkeypatch.setenv("WATCH_TRANSCRIPTION_MODEL", "test/speech")
    monkeypatch.setenv("WATCH_BROWSER_MODEL", "test/browser")


@pytest.fixture
def services(clip, monkeypatch):
    requests = []
    settings = {"chat_status": 200, "audio_status": 200, "empty": False}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, status, data, content_type="application/json"):
            raw = data if isinstance(data, bytes) else json.dumps(data).encode()
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            if self.path == "/api/v1/inference/models":
                self.reply(200, {"data": [{"id": m} for m in ["test/vision", "test/speech", "test/browser"]]})
            elif self.path == "/video.mp4":
                self.reply(200, clip.read_bytes(), "video/mp4")
            elif self.path == "/page":
                self.reply(
                    200,
                    b'<html><head><title>Video fixture</title></head><body><h1>Red then blue demonstration</h1><video src="/video.mp4"></video><a href="/video.mp4">Watch the clip</a></body></html>',
                    "text/html",
                )
            else:
                self.reply(404, {"error": "missing"})

        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length", "0")))
            requests.append({"path": self.path, "headers": dict(self.headers), "body": body})
            if self.path == "/api/v1/inference/audio/transcriptions":
                self.reply(settings["audio_status"], {"text": "Audio fixture transcript."})
            else:
                self.reply(
                    settings["chat_status"],
                    {
                        "choices": [
                            {
                                "message": {
                                    "content": ""
                                    if settings["empty"]
                                    else "[00:00] Test evidence from controlled gateway."
                                },
                                "finish_reason": "stop",
                            }
                        ],
                        "usage": {"prompt_tokens": 100, "completion_tokens": 15, "total_tokens": 115},
                    },
                )

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"
    monkeypatch.setenv("STIMULIR_API_BASE", base)
    yield base, requests, settings
    server.shutdown()
    server.server_close()
