"""CHRONOS optional LLM provider layer.

Supports local Ollama (via httpx), Gemini (official Google GenAI SDK),
deterministic Mock (for unit/integration tests), and a None provider.
Includes sha256 disk caching, exponential backoff on 429/5xx, and clear
troubleshooting messages.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Protocol, Sequence, runtime_checkable

import httpx
from dotenv import load_dotenv

load_dotenv()

DEFAULT_CACHE_PATH = Path(__file__).resolve().parent / "llm_cache.jsonl"


@dataclass(frozen=True)
class LLMResult:
    """Standardized output from any LLM provider."""

    text: str
    model: str
    provider: str
    latency_ms: float
    tokens_in: int | None = None
    tokens_out: int | None = None
    cached: bool = False
    truncated: bool = False


@runtime_checkable
class LLMProvider(Protocol):
    """Protocol for LLM generation."""

    provider_name: str
    model_name: str

    def generate(
        self,
        system: str,
        prompt: str,
        max_tokens: int | None = None,
        bypass_cache: bool = False,
        json_mode: bool = False,
    ) -> LLMResult:
        """Generate response text given a system prompt and user prompt."""
        ...


class LLMCache:
    """Disk-backed JSONL cache keyed by sha256(provider, model, json_mode, system, prompt)."""

    def __init__(self, cache_path: Path | str | None = None) -> None:
        self.cache_path = Path(cache_path or DEFAULT_CACHE_PATH)
        self._entries: dict[str, dict[str, Any]] = {}
        self._load()

    def _make_key(
        self,
        provider: str,
        model: str,
        system: str,
        prompt: str,
        json_mode: bool = False,
    ) -> str:
        payload = f"{provider.strip().lower()}::{model.strip()}::{json_mode}::{system}::{prompt}"
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def _load(self) -> None:
        if not self.cache_path.is_file():
            return
        try:
            with open(self.cache_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        data = json.loads(line)
                        k = data.get("key")
                        if k and "result" in data:
                            self._entries[k] = data["result"]
                    except json.JSONDecodeError:
                        continue
        except OSError:
            pass

    def get(
        self,
        provider: str,
        model: str,
        system: str,
        prompt: str,
        json_mode: bool = False,
    ) -> LLMResult | None:
        key = self._make_key(provider, model, system, prompt, json_mode)
        res_data = self._entries.get(key)
        if res_data is None:
            return None
        return LLMResult(
            text=res_data["text"],
            model=res_data.get("model", model),
            provider=res_data.get("provider", provider),
            latency_ms=res_data.get("latency_ms", 0.0),
            tokens_in=res_data.get("tokens_in"),
            tokens_out=res_data.get("tokens_out"),
            cached=True,
            truncated=res_data.get("truncated", False),
        )

    def put(
        self,
        provider: str,
        model: str,
        system: str,
        prompt: str,
        result: LLMResult,
        json_mode: bool = False,
    ) -> None:
        key = self._make_key(provider, model, system, prompt, json_mode)
        res_dict = {
            "text": result.text,
            "model": result.model,
            "provider": result.provider,
            "latency_ms": result.latency_ms,
            "tokens_in": result.tokens_in,
            "tokens_out": result.tokens_out,
            "truncated": result.truncated,
        }
        self._entries[key] = res_dict
        try:
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.cache_path, "a", encoding="utf-8") as f:
                entry = {
                    "key": key,
                    "provider": provider,
                    "model": model,
                    "system": system,
                    "prompt": prompt,
                    "json_mode": json_mode,
                    "result": res_dict,
                }
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except OSError:
            pass


class NoneLLMProvider:
    """Stub provider when LLM integration is disabled (LLM_PROVIDER=none)."""

    provider_name: str = "none"
    model_name: str = "none"

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        pass

    def generate(
        self,
        system: str,
        prompt: str,
        max_tokens: int | None = None,
        bypass_cache: bool = False,
        json_mode: bool = False,
    ) -> LLMResult:
        raise RuntimeError(
            "LLM provider is set to 'none'. Set LLM_PROVIDER=ollama, gemini, or mock "
            "in your .env or environment to enable grounded generation."
        )


class MockLLMProvider:
    """Deterministic mock provider for offline tests and frontend demo simulations."""

    provider_name: str = "mock"

    def __init__(
        self,
        model: str = "mock-chronos",
        responses: Sequence[str] | None = None,
        default_response: str | None = None,
        cache: LLMCache | None = None,
    ) -> None:
        self.model_name = model
        self.responses = list(responses) if responses else []
        self.default_response = default_response or '{"answer": "Mock grounded answer.", "citations": [], "abstained": false}'
        self._idx = 0
        self.cache = cache

    def generate(
        self,
        system: str,
        prompt: str,
        max_tokens: int | None = None,
        bypass_cache: bool = False,
        json_mode: bool = False,
    ) -> LLMResult:
        if self.cache and not bypass_cache:
            hit = self.cache.get(
                self.provider_name, self.model_name, system, prompt, json_mode
            )
            if hit is not None:
                return hit

        t0 = time.perf_counter()
        if self.responses:
            text = self.responses[self._idx % len(self.responses)]
            self._idx += 1
        else:
            text = self.default_response

        latency_ms = (time.perf_counter() - t0) * 1000.0
        res = LLMResult(
            text=text,
            model=self.model_name,
            provider=self.provider_name,
            latency_ms=round(latency_ms, 2),
            tokens_in=len(prompt.split()),
            tokens_out=len(text.split()),
            cached=False,
            truncated=False,
        )
        if self.cache and not bypass_cache:
            self.cache.put(
                self.provider_name, self.model_name, system, prompt, res, json_mode
            )
        return res


class OllamaProvider:
    """Local Ollama client using httpx with exponential backoff retry."""

    provider_name: str = "ollama"

    def __init__(
        self,
        model: str | None = None,
        base_url: str | None = None,
        timeout_s: float | None = None,
        max_tokens: int | None = None,
        num_ctx: int = 8192,
        keep_alive: str = "30m",
        cache: LLMCache | None = None,
        backoff_base: float = 0.5,
        max_retries: int = 4,
        client: httpx.Client | None = None,
    ) -> None:
        self.model_name = model or os.getenv("LLM_MODEL", "llama3.2:1b")
        raw_url = base_url or os.getenv("OLLAMA_URL", "http://127.0.0.1:11434")
        self.base_url = raw_url.rstrip("/")
        timeout_env = float(os.getenv("LLM_TIMEOUT_S", "120"))
        self.timeout_s = timeout_s if timeout_s is not None else timeout_env
        self.max_tokens = max_tokens or int(os.getenv("LLM_MAX_TOKENS", "1024"))
        self.num_ctx = max(8192, num_ctx)
        self.keep_alive = keep_alive
        self.cache = cache if cache is not None else LLMCache()
        self.backoff_base = backoff_base
        self.max_retries = max_retries
        self._client = client

    def generate(
        self,
        system: str,
        prompt: str,
        max_tokens: int | None = None,
        bypass_cache: bool = False,
        json_mode: bool = False,
    ) -> LLMResult:
        if self.cache and not bypass_cache:
            hit = self.cache.get(
                self.provider_name, self.model_name, system, prompt, json_mode
            )
            if hit is not None:
                return hit

        limit = max_tokens or self.max_tokens
        endpoint = f"{self.base_url}/api/chat"
        payload: dict[str, Any] = {
            "model": self.model_name,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "stream": False,
            "keep_alive": self.keep_alive,
            "options": {
                "temperature": 0.0,
                "num_predict": limit,
                "num_ctx": self.num_ctx,
            },
        }
        if json_mode:
            payload["format"] = "json"

        client = self._client or httpx.Client(timeout=self.timeout_s)
        should_close = self._client is None
        last_error: Exception | None = None

        try:
            for attempt in range(1, self.max_retries + 1):
                try:
                    t0 = time.perf_counter()
                    resp = client.post(endpoint, json=payload)
                    latency_ms = (time.perf_counter() - t0) * 1000.0

                    if resp.status_code == 404:
                        raise RuntimeError(
                            f"Ollama model '{self.model_name}' was not found at {self.base_url}. "
                            f"Pull it first by running: ollama pull {self.model_name}"
                        )

                    if resp.status_code in (429, 500, 502, 503, 504):
                        if attempt == self.max_retries:
                            resp.raise_for_status()
                        sleep_s = self.backoff_base * (2 ** (attempt - 1))
                        time.sleep(sleep_s)
                        continue

                    resp.raise_for_status()
                    data = resp.json()
                    message = data.get("message", {})
                    text = message.get("content", "")
                    tokens_in = data.get("prompt_eval_count")
                    tokens_out = data.get("eval_count")
                    done_reason = data.get("done_reason", "")
                    truncated = done_reason == "length" or (
                        limit is not None
                        and tokens_out is not None
                        and tokens_out >= limit
                    )

                    result = LLMResult(
                        text=text,
                        model=self.model_name,
                        provider=self.provider_name,
                        latency_ms=round(latency_ms, 2),
                        tokens_in=tokens_in,
                        tokens_out=tokens_out,
                        cached=False,
                        truncated=truncated,
                    )
                    if self.cache and not bypass_cache:
                        self.cache.put(
                            self.provider_name,
                            self.model_name,
                            system,
                            prompt,
                            result,
                            json_mode,
                        )
                    return result

                except httpx.ConnectError as exc:
                    raise RuntimeError(
                        f"Ollama server is not running or unreachable at {self.base_url}. "
                        "Ensure the Ollama application or daemon is active (e.g., 'ollama serve')."
                    ) from exc
                except httpx.HTTPStatusError as exc:
                    last_error = exc
                    if exc.response.status_code in (429, 500, 502, 503, 504) and attempt < self.max_retries:
                        sleep_s = self.backoff_base * (2 ** (attempt - 1))
                        time.sleep(sleep_s)
                        continue
                    raise
                except httpx.RequestError as exc:
                    last_error = exc
                    if attempt < self.max_retries:
                        sleep_s = self.backoff_base * (2 ** (attempt - 1))
                        time.sleep(sleep_s)
                        continue
                    raise
        finally:
            if should_close:
                client.close()

        if last_error:
            raise last_error
        raise RuntimeError("Ollama generation failed after maximum retries.")


class GeminiProvider:
    """Official Google GenAI SDK provider with exponential backoff retry."""

    provider_name: str = "gemini"

    def __init__(
        self,
        model: str | None = None,
        api_key: str | None = None,
        timeout_s: float | None = None,
        max_tokens: int | None = None,
        cache: LLMCache | None = None,
        backoff_base: float = 1.0,
        max_retries: int = 4,
    ) -> None:
        self.model_name = model or os.getenv("LLM_MODEL", "gemini-2.0-flash")
        self.api_key = api_key or os.getenv("GEMINI_API_KEY", "").strip()
        timeout_env = float(os.getenv("LLM_TIMEOUT_S", "120"))
        self.timeout_s = timeout_s if timeout_s is not None else timeout_env
        self.max_tokens = max_tokens or int(os.getenv("LLM_MAX_TOKENS", "1024"))
        self.cache = cache if cache is not None else LLMCache()
        self.backoff_base = backoff_base
        self.max_retries = max_retries

    def _get_client(self) -> Any:
        if not self.api_key:
            raise ValueError(
                "GEMINI_API_KEY is not set. Provide an API key in your .env or environment "
                "to use the Gemini provider."
            )
        try:
            from google import genai
        except ImportError as exc:
            raise ImportError(
                "Google GenAI SDK is not installed. Install with: pip install google-genai "
                "or pip install -e '.[llm]'"
            ) from exc
        return genai.Client(api_key=self.api_key)

    def generate(
        self,
        system: str,
        prompt: str,
        max_tokens: int | None = None,
        bypass_cache: bool = False,
        json_mode: bool = False,
    ) -> LLMResult:
        if self.cache and not bypass_cache:
            hit = self.cache.get(
                self.provider_name, self.model_name, system, prompt, json_mode
            )
            if hit is not None:
                return hit

        client = self._get_client()
        from google.genai import types

        limit = max_tokens or self.max_tokens
        config_kwargs: dict[str, Any] = {
            "system_instruction": system,
            "temperature": 0.0,
            "max_output_tokens": limit,
        }
        if json_mode:
            config_kwargs["response_mime_type"] = "application/json"
        config = types.GenerateContentConfig(**config_kwargs)

        last_error: Exception | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                t0 = time.perf_counter()
                response = client.models.generate_content(
                    model=self.model_name,
                    contents=prompt,
                    config=config,
                )
                latency_ms = (time.perf_counter() - t0) * 1000.0

                text = getattr(response, "text", "") or ""
                usage = getattr(response, "usage_metadata", None)
                tokens_in = getattr(usage, "prompt_token_count", None) if usage else None
                tokens_out = getattr(usage, "candidates_token_count", None) if usage else None

                candidates = getattr(response, "candidates", None) or []
                truncated = False
                if candidates:
                    finish_reason = str(getattr(candidates[0], "finish_reason", "")).upper()
                    if "MAX_TOKENS" in finish_reason or "LENGTH" in finish_reason:
                        truncated = True
                if limit is not None and tokens_out is not None and tokens_out >= limit:
                    truncated = True

                result = LLMResult(
                    text=text,
                    model=self.model_name,
                    provider=self.provider_name,
                    latency_ms=round(latency_ms, 2),
                    tokens_in=tokens_in,
                    tokens_out=tokens_out,
                    cached=False,
                    truncated=truncated,
                )
                if self.cache and not bypass_cache:
                    self.cache.put(
                        self.provider_name,
                        self.model_name,
                        system,
                        prompt,
                        result,
                        json_mode,
                    )
                return result

            except Exception as exc:
                last_error = exc
                err_str = str(exc).lower()
                is_transient = "429" in err_str or "quota" in err_str or "503" in err_str or "500" in err_str
                if is_transient and attempt < self.max_retries:
                    sleep_s = self.backoff_base * (2 ** (attempt - 1))
                    time.sleep(sleep_s)
                    continue
                raise

        if last_error:
            raise last_error
        raise RuntimeError("Gemini generation failed after maximum retries.")


def get_llm_provider(
    provider: str | None = None,
    model: str | None = None,
    cache: LLMCache | None = None,
    **kwargs: Any,
) -> LLMProvider:
    """Factory creating an LLMProvider based on explicit name or LLM_PROVIDER env."""
    p_name = (provider or os.getenv("LLM_PROVIDER", "none")).strip().lower()

    if p_name in ("none", "", "disabled"):
        return NoneLLMProvider()
    if p_name == "mock":
        return MockLLMProvider(model=model or "mock-chronos", cache=cache, **kwargs)
    if p_name == "ollama":
        return OllamaProvider(model=model, cache=cache, **kwargs)
    if p_name in ("gemini", "google"):
        return GeminiProvider(model=model, cache=cache, **kwargs)

    raise ValueError(
        f"Unknown LLM provider '{p_name}'. Supported providers: 'ollama', 'gemini', 'mock', 'none'."
    )
