import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from browse import public_web_url, snapshot, web_url
from download import _common, download_url, fetch_captions, select_caption
from gateway import GatewayError
from runtime import diagnostic, process_env, public_url


def test_real_browser_observes_page(services, configured):
    page = snapshot(services[0] + "/page", os.getenv("WATCH_TEST_CHROMIUM", "/usr/bin/chromium"), allow_private=True)
    assert page["title"] == "Video fixture"
    assert "Red then blue" in page["text"]
    assert any(link["url"].endswith("/video.mp4") for link in page["observed_links"])
    assert "test-workspace-key" not in json.dumps(page)


def test_browser_to_stimulir_cli(services, configured):
    p = subprocess.run(
        [
            sys.executable,
            "scripts/browse.py",
            services[0] + "/page",
            "--executable",
            os.getenv("WATCH_TEST_CHROMIUM", "/usr/bin/chromium"),
            "--allow-private",
        ],
        capture_output=True,
        text=True,
        timeout=110,
        check=False,
    )
    assert p.returncode == 0, p.stderr + p.stdout
    data = json.loads(p.stdout)
    assert data["status"] == "inspected" and data["analysis"]
    request = services[1][-1]
    body = json.loads(request["body"])
    assert body["model"] == "test/browser"
    assert request["headers"]["X-Project-Id"] == "test-project"
    assert "Video fixture" in body["messages"][1]["content"]


def test_browser_worker_credentials_removed(monkeypatch):
    monkeypatch.setattr("browse.public_web_url", lambda _: True)
    monkeypatch.setenv("STIMULIR_API_KEY", "a-secret")
    monkeypatch.setenv("OPENAI_API_KEY", "b-secret")
    monkeypatch.setenv("BROWSER_USE_API_KEY", "c-secret")
    monkeypatch.setenv("BH_CHROME_PATH", "/private/profile")

    def fake_run(cmd, **kwargs):
        assert all(
            k not in kwargs["env"]
            for k in ["STIMULIR_API_KEY", "OPENAI_API_KEY", "BROWSER_USE_API_KEY", "BH_CHROME_PATH"]
        )
        assert kwargs["env"]["PYTHON_DOTENV_DISABLED"] == "1"
        assert not (Path(kwargs["cwd"]) / ".env").exists()
        return subprocess.CompletedProcess(
            cmd, 0, json.dumps({"url": "https://example.com", "text": "hello", "links": []}), ""
        )

    monkeypatch.setattr("browse.subprocess.run", fake_run)
    assert snapshot("https://example.com")["text"] == "hello"


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "https://user:secret@example.com",
        "javascript:alert(1)",
        "https://example.com:bad",
    ],
)
def test_invalid_web_urls(url):
    assert not web_url(url)
    with pytest.raises(GatewayError):
        snapshot(url)


def test_fresh_browser_error_is_actionable(monkeypatch):
    monkeypatch.setattr("browse.public_web_url", lambda _: True)
    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired("browser", 110)

    monkeypatch.setattr("browse.subprocess.run", timeout)
    with pytest.raises(GatewayError, match="timed out"):
        snapshot("https://example.com")


@pytest.mark.parametrize("host", ["127.0.0.1", "10.1.2.3", "169.254.169.254", "[::1]", "localhost"])
def test_private_browser_destinations_are_blocked(host, monkeypatch):
    monkeypatch.setattr("browse.subprocess.run", lambda *a, **kw: pytest.fail("browser started"))
    url = f"http://{host}/secret"
    assert not public_web_url(url)
    with pytest.raises(GatewayError, match="publicly resolving"):
        snapshot(url)


def test_private_redirect_evidence_is_discarded(monkeypatch):
    monkeypatch.setattr("browse.socket.getaddrinfo", lambda *a: [(None, None, None, None, ("93.184.215.14", 0))] if a[0] == "example.com" else [(None, None, None, None, ("127.0.0.1", 0))])
    monkeypatch.setattr("browse.subprocess.run", lambda *a, **kw: subprocess.CompletedProcess(a, 0, json.dumps({"url": "http://internal.test/secret", "text": "private", "links": []}), ""))
    with pytest.raises(GatewayError, match="discarded"):
        snapshot("https://example.com/page")


def test_private_observed_links_are_not_returned(monkeypatch):
    monkeypatch.setattr("browse.socket.getaddrinfo", lambda host, *_: [(None, None, None, None, (("93.184.215.14" if host == "example.com" else "127.0.0.1"), 0))])
    payload = {"url": "https://example.com/page", "text": "public", "links": [
        {"url": "http://internal.test/secret", "kind": "a"},
        {"url": "https://example.com/video.mp4", "kind": "video"},
    ]}
    monkeypatch.setattr("browse.subprocess.run", lambda *a, **kw: subprocess.CompletedProcess(a, 0, json.dumps(payload), ""))
    page = snapshot("https://example.com/page")
    assert [link["url"] for link in page["observed_links"]] == ["https://example.com/video.mp4"]


def test_real_ytdlp_direct_video(services, tmp_path):
    url = services[0] + "/video.mp4"
    context = fetch_captions(url, tmp_path)
    media = download_url(url, tmp_path, context=context)
    assert Path(media["video_path"]).is_file()
    assert Path(media["video_path"]).stat().st_size > 1000
    assert Path(media["video_path"]).is_relative_to(tmp_path)
    assert media["subtitle_path"] is None


def test_downloader_ignores_other_accounts_config(tmp_path):
    cmd = _common(tmp_path)
    for option in [
        "--ignore-config",
        "--no-plugin-dirs",
        "--no-cookies",
        "--no-cookies-from-browser",
        "--max-filesize",
        "--no-playlist",
    ]:
        assert option in cmd


def test_caption_source_language_is_preserved():
    info = {"extractor_key": "Youtube", "automatic_captions": {"de-orig": [1], "en": [1]}, "subtitles": {}}
    assert select_caption(info)["key"] == "de-orig"
    assert select_caption(info, "en")["provenance"] == "requested translation"


def test_url_secrets_and_process_env(configured, monkeypatch):
    monkeypatch.setenv("OTHER_TOKEN", "private")
    assert "OTHER_TOKEN" not in process_env()
    assert "STIMULIR_API_KEY" not in process_env()
    assert public_url("https://user:pass@example.com/a?token=secret#frag") == "https://example.com/a"
    assert (
        public_url("https://www.youtube.com/watch?v=abc&token=secret")
        == "https://www.youtube.com/watch?v=abc"
    )
    error = diagnostic("failed test-workspace-key-never-send-to-browser https://x.example/video?token=secret")
    assert "secret" not in error and "test-workspace-key" not in error
