"""Phase 7 tests — optional LLM provider layer (zero network calls)."""

from __future__ import annotations

from unittest.mock import MagicMock
import httpx
import pytest

from core.llm import (
    LLMCache,
    MockLLMProvider,
    NoneLLMProvider,
    OllamaProvider,
    GeminiProvider,
    get_llm_provider,
)


def test_mock_provider():
    provider = MockLLMProvider(
        model="test-mock",
        responses=['{"answer": "Mocked test answer", "citations": []}'],
    )
    assert provider.provider_name == "mock"
    assert provider.model_name == "test-mock"

    res = provider.generate(system="You are a legal assistant", prompt="What is Title 01?")
    assert res.text == '{"answer": "Mocked test answer", "citations": []}'
    assert res.provider == "mock"
    assert res.cached is False
    assert res.tokens_in is not None
    assert res.tokens_out is not None


def test_cache_hit_skips_client(tmp_path):
    cache_file = tmp_path / "llm_cache.jsonl"
    cache = LLMCache(cache_file)

    mock_client = MagicMock()
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "message": {"content": "Fresh generation"},
        "prompt_eval_count": 12,
        "eval_count": 5,
    }
    mock_client.post.return_value = mock_resp

    provider = OllamaProvider(
        model="llama3.2:1b",
        cache=cache,
        client=mock_client,
        backoff_base=0.01,
    )

    # First call: hits client and writes to cache
    res1 = provider.generate(system="sys", prompt="q1")
    assert res1.text == "Fresh generation"
    assert res1.cached is False
    assert mock_client.post.call_count == 1

    # Second call: served from cache, client NOT called again
    res2 = provider.generate(system="sys", prompt="q1")
    assert res2.text == "Fresh generation"
    assert res2.cached is True
    assert mock_client.post.call_count == 1

    # Bypass cache flag: forces client call again
    res3 = provider.generate(system="sys", prompt="q1", bypass_cache=True)
    assert res3.text == "Fresh generation"
    assert res3.cached is False
    assert mock_client.post.call_count == 2


def test_retry_logic_with_fake_429():
    mock_client = MagicMock()

    resp_429 = httpx.Response(
        status_code=429,
        request=httpx.Request("POST", "http://127.0.0.1:11434/api/chat"),
    )
    resp_200 = httpx.Response(
        status_code=200,
        request=httpx.Request("POST", "http://127.0.0.1:11434/api/chat"),
        json={
            "message": {"content": "Succeeded after retry"},
            "prompt_eval_count": 10,
            "eval_count": 8,
        },
    )

    # 429 on first try, 200 on second try
    mock_client.post.side_effect = [resp_429, resp_200]

    cache = LLMCache()
    provider = OllamaProvider(
        model="llama3.2:1b",
        cache=cache,
        client=mock_client,
        backoff_base=0.001,
        max_retries=4,
    )

    res = provider.generate(system="sys", prompt="retry_prompt", bypass_cache=True)
    assert res.text == "Succeeded after retry"
    assert mock_client.post.call_count == 2


def test_none_provider_raises_clear_error():
    provider = NoneLLMProvider()
    with pytest.raises(RuntimeError) as exc_info:
        provider.generate(system="sys", prompt="prompt")
    assert "LLM provider is set to 'none'" in str(exc_info.value)

    # Factory with "none"
    p2 = get_llm_provider("none")
    with pytest.raises(RuntimeError) as exc_info2:
        p2.generate(system="sys", prompt="prompt")
    assert "LLM provider is set to 'none'" in str(exc_info2.value)


def test_ollama_not_running_error():
    mock_client = MagicMock()
    mock_client.post.side_effect = httpx.ConnectError("Connection refused")

    provider = OllamaProvider(
        model="llama3.2:1b",
        client=mock_client,
        backoff_base=0.001,
    )
    with pytest.raises(RuntimeError) as exc_info:
        provider.generate(system="sys", prompt="prompt", bypass_cache=True)
    assert "Ollama server is not running or unreachable" in str(exc_info.value)


def test_gemini_missing_key_error():
    provider = GeminiProvider(api_key="")
    with pytest.raises(ValueError) as exc_info:
        provider.generate(system="sys", prompt="prompt")
    assert "GEMINI_API_KEY is not set" in str(exc_info.value)

def test_ollama_payload_has_num_ctx_keep_alive_stream_false():
    mock_client = MagicMock()
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "message": {"content": "ok"},
        "prompt_eval_count": 10,
        "eval_count": 1,
        "done_reason": "stop",
    }
    mock_client.post.return_value = mock_resp

    provider = OllamaProvider(model="llama3.2:3b", client=mock_client)
    provider.generate(system="s", prompt="p", bypass_cache=True)

    payload = mock_client.post.call_args.kwargs.get("json")
    assert payload is not None
    assert payload["stream"] is False
    assert payload["keep_alive"] == "30m"
    assert payload["options"]["num_ctx"] >= 8192


def test_ollama_json_mode_sets_format_json():
    mock_client = MagicMock()
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "message": {"content": '{"answer":"x","citations":[],"abstained":false}'},
        "prompt_eval_count": 10,
        "eval_count": 5,
        "done_reason": "stop",
    }
    mock_client.post.return_value = mock_resp

    provider = OllamaProvider(model="llama3.2:3b", client=mock_client)
    provider.generate(system="s", prompt="p", bypass_cache=True, json_mode=True)

    payload = mock_client.post.call_args.kwargs.get("json")
    assert payload.get("format") == "json"


def test_ollama_truncation_flag_propagates_and_round_trips_cache(tmp_path):
    cache_file = tmp_path / "llm_cache.jsonl"
    cache = LLMCache(cache_file)

    mock_client = MagicMock()
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "message": {"content": "partial"},
        "prompt_eval_count": 10,
        "eval_count": 1024,
        "done_reason": "length",
    }
    mock_client.post.return_value = mock_resp

    p1 = OllamaProvider(
        model="llama3.2:3b", cache=cache, client=mock_client, backoff_base=0.001
    )
    # NOTE: do NOT pass bypass_cache=True — that also skips the cache *write*,
    # so the second provider would see an empty cache and re-hit HTTP.
    r1 = p1.generate(system="s", prompt="p")
    assert r1.truncated is True
    assert r1.cached is False

    p2 = OllamaProvider(
        model="llama3.2:3b", cache=LLMCache(cache_file), client=MagicMock()
    )
    r2 = p2.generate(system="s", prompt="p")
    assert r2.cached is True
    assert r2.truncated is True


def test_gemini_json_mode_sets_response_mime_type(monkeypatch, tmp_path):
    import sys
    import types as pytypes

    captured: dict = {}

    class FakeConfig:
        def __init__(self, **kwargs):
            captured["config"] = kwargs

    class FakeModels:
        def generate_content(self, model, contents, config):
            class R:
                text = '{"answer":"x","citations":[],"abstained":false}'
                usage_metadata = None
                candidates = []

            return R()

    class FakeClient:
        def __init__(self, api_key):
            self.models = FakeModels()

    fake_genai = pytypes.ModuleType("google.genai")
    fake_genai.Client = FakeClient
    fake_genai.types = pytypes.SimpleNamespace(GenerateContentConfig=FakeConfig)
    fake_google = sys.modules.get("google") or pytypes.ModuleType("google")
    monkeypatch.setitem(sys.modules, "google", fake_google)
    monkeypatch.setitem(sys.modules, "google.genai", fake_genai)
    monkeypatch.setattr(fake_google, "genai", fake_genai, raising=False)

    p = GeminiProvider(
        model="gemini-2.0-flash", api_key="fake",
        cache=LLMCache(cache_path=tmp_path / "g.jsonl"),
    )
    p.generate(system="s", prompt="p", bypass_cache=True, json_mode=True)
    assert captured["config"].get("response_mime_type") == "application/json"
