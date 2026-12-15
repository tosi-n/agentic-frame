import json

import httpx
import pytest
from gateway import Gateway, GatewayError, inference_base, transcript_segments


@pytest.mark.parametrize("value", ["https://api.stimulir.com", "https://api.stimulir.com/api/v1/inference/"])
def test_base_has_one_inference_prefix(value):
    assert inference_base(value) == "https://api.stimulir.com/api/v1/inference"


@pytest.mark.parametrize(
    "value",
    [
        "http://example.com",
        "https://user:pass@example.com",
        "https://example.com/?key=s",
        "file:///etc/passwd",
        "https://example.com/wrong",
    ],
)
def test_invalid_gateway_configuration(value):
    with pytest.raises(GatewayError):
        inference_base(value)


def test_headers_and_no_provider_fallback(configured, monkeypatch):
    monkeypatch.setenv("STIMULIR_API_BASE", "https://gateway.example.com")
    seen = []

    def transport(req):
        seen.append(req)
        return httpx.Response(503, json={"error": "secret test-workspace-key-never-send-to-browser"})

    gateway = Gateway(client=httpx.Client(transport=httpx.MockTransport(transport)))
    with pytest.raises(GatewayError, match="HTTP 503") as error:
        gateway.chat("vision", "system", "question")
    assert len(seen) == 1
    assert seen[0].url == "https://gateway.example.com/api/v1/inference/chat/completions"
    assert seen[0].headers["X-Project-Id"] == "test-project"
    assert "secret" not in str(error.value)
    assert json.loads(seen[0].content)["stream"] is False


@pytest.mark.parametrize(
    "body",
    [
        [],
        {"choices": []},
        {"choices": [{"message": {"content": ""}}]},
        {"choices": [{"message": {"content": "cut off"}, "finish_reason": "length"}]},
        {"choices": [{"message": {"content": "claimed success", "tool_calls": [{"id": "x"}]}}]},
    ],
)
def test_bad_chat_outputs_fail(configured, body):
    gateway = Gateway(
        client=httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(200, json=body)))
    )
    with pytest.raises(GatewayError):
        gateway.chat("vision", "system", "question")


def test_chunk_timing_is_honest():
    rows, precision = transcript_segments({"text": "hello"}, 120, 5)
    assert precision == "chunk"
    assert rows == [{"start": 120, "end": 125, "text": "hello"}]
    rows, precision = transcript_segments(
        {"text": "hello", "segments": [{"start": 1, "end": 2, "text": "hello"}]}, 120, 5
    )
    assert precision == "segment" and rows[0]["start"] == 121


@pytest.mark.parametrize(
    "segment",
    [
        dict(start=-1, end=2, text="bad"),
        dict(start=0, end=1000, text="bad"),
        dict(start=float("nan"), end=2, text="bad"),
        dict(start=True, end=2, text="bad"),
    ],
)
def test_invalid_asr_timestamps(segment):
    with pytest.raises(GatewayError):
        transcript_segments({"text": "bad", "segments": [segment]}, 120, 5)


def test_transcription_gateway_contract(configured, services, tmp_path):
    base, requests, _ = services
    path = tmp_path / "audio.wav"
    path.write_bytes(b"RIFF" + b"\0" * 100)
    gateway = Gateway()
    assert gateway.transcribe(path, "test/speech")["text"]
    gateway.close()
    body = requests[0]["body"]
    assert b'name="response_format"\r\n\r\njson' in body
    assert b"verbose_json" not in body and b'name="prompt"' not in body
    assert requests[0]["path"] == "/api/v1/inference/audio/transcriptions"
