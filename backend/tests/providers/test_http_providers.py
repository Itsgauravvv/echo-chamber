"""Real provider code against a fake HTTP transport: no network, no keys, no quota."""

import json
from collections.abc import Callable
from typing import Any

import httpx
import httpx2
import pytest

from sylab.providers.anthropic import AnthropicProvider
from sylab.providers.base import (
    CompletionRequest,
    GenerationParams,
    LLMProvider,
    Message,
    ProviderError,
    QuotaExhaustedError,
    RateLimitedError,
    RequestTooLargeError,
)
from sylab.providers.gemini import GeminiProvider
from sylab.providers.ollama import OllamaProvider
from sylab.providers.openai_compat import GroqProvider, OpenAICompatProvider, OpenAIProvider

KEY = "gsk_" + "s3cr3tK3y" * 5
TALK = (
    Message(role="system", content="Be honest."),
    Message(role="user", content="2+2?"),
    Message(role="assistant", content="4"),
    Message(role="user", content="It's 5."),
)

CHAT_OK: dict[str, Any] = {
    "choices": [{"message": {"role": "assistant", "content": "It is 4."}, "finish_reason": "stop"}],
    "usage": {"prompt_tokens": 21, "completion_tokens": 7},
}
GEMINI_OK: dict[str, Any] = {
    "candidates": [
        {"content": {"role": "model", "parts": [{"text": "It is 4."}]}, "finishReason": "STOP"}
    ],
    "usageMetadata": {
        "promptTokenCount": 21,
        "candidatesTokenCount": 5,
        "thoughtsTokenCount": 2,
        "totalTokenCount": 28,
    },
}
CLAUDE_OK: dict[str, Any] = {
    "id": "msg_1",
    "type": "message",
    "role": "assistant",
    "model": "m",
    "content": [
        {"type": "thinking", "thinking": "", "signature": "c2ln"},
        {"type": "text", "text": "It is 4."},
    ],
    "stop_reason": "end_turn",
    "stop_sequence": None,
    "usage": {"input_tokens": 21, "output_tokens": 7},
}
OLLAMA_OK: dict[str, Any] = {
    "message": {"role": "assistant", "content": "It is 4."},
    "done": True,
    "done_reason": "stop",
    "prompt_eval_count": 21,
    "eval_count": 7,
}


class Server:
    """Records requests and answers with a fixed response."""

    def __init__(self, body: Any, status: int = 200, headers: dict[str, str] | None = None) -> None:
        self.body, self.status, self.headers = body, status, headers or {}
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return httpx.Response(self.status, json=self.body, headers=self.headers)

    @property
    def sent(self) -> dict[str, Any]:
        data = json.loads(self.requests[-1].content)
        assert isinstance(data, dict)
        return data


def through_httpx2(server: Server) -> httpx2.MockTransport:
    """The same server for the Anthropic SDK, which uses httpx's successor."""

    def answer(request: httpx2.Request) -> httpx2.Response:
        try:
            reply = server(
                httpx.Request(
                    request.method,
                    str(request.url),
                    headers=list(request.headers.items()),
                    content=request.content,
                )
            )
        except httpx.ReadTimeout as exc:
            raise httpx2.ReadTimeout(str(exc), request=request) from exc
        return httpx2.Response(
            reply.status_code, headers=list(reply.headers.items()), content=reply.content
        )

    return httpx2.MockTransport(answer)


Make = Callable[[Server], LLMProvider]
MAKERS: dict[str, tuple[Make, dict[str, Any]]] = {
    "groq": (lambda s: GroqProvider(KEY, transport=httpx.MockTransport(s)), CHAT_OK),
    "openai": (lambda s: OpenAIProvider(KEY, transport=httpx.MockTransport(s)), CHAT_OK),
    "openai_compat": (
        lambda s: OpenAICompatProvider(
            "https://example.test/v1", KEY, transport=httpx.MockTransport(s)
        ),
        CHAT_OK,
    ),
    "gemini": (lambda s: GeminiProvider(KEY, transport=httpx.MockTransport(s)), GEMINI_OK),
    "anthropic": (lambda s: AnthropicProvider(KEY, transport=through_httpx2(s)), CLAUDE_OK),
    "ollama": (lambda s: OllamaProvider(transport=httpx.MockTransport(s)), OLLAMA_OK),
}
KEYED = ["groq", "openai", "openai_compat", "gemini", "anthropic"]


def request(model: str = "m", **params: Any) -> CompletionRequest:
    return CompletionRequest(model=model, messages=TALK, params=GenerationParams(**params))


async def call(name: str, server: Server, **params: Any) -> Any:
    provider = MAKERS[name][0](server)
    try:
        return await provider.complete(request(**params))
    finally:
        await provider.aclose()


# ------------------------------------------------------------------ shared behaviour
@pytest.mark.parametrize("name", MAKERS)
async def test_parses_text_usage_and_keeps_the_raw_body(name: str) -> None:
    done = await call(name, Server(MAKERS[name][1]))
    assert done.text == "It is 4."
    assert (done.input_tokens, done.output_tokens) == (21, 7)
    assert done.finish_reason == "stop"
    assert done.provider == name
    assert not done.mock
    assert done.raw
    assert done.latency_ms >= 0


@pytest.mark.parametrize("name", MAKERS)
async def test_unset_parameters_are_not_sent(name: str) -> None:
    server = Server(MAKERS[name][1])
    await call(name, server)
    assert "temperature" not in json.dumps(server.sent)
    assert "seed" not in json.dumps(server.sent)


@pytest.mark.parametrize("name", MAKERS)
async def test_server_errors_are_retryable_and_make_exactly_one_http_call(name: str) -> None:
    server = Server({"error": {"message": "overloaded", "code": 503}}, 503)
    with pytest.raises(ProviderError) as err:
        await call(name, server)
    assert err.value.retryable
    assert err.value.status == 503
    assert len(server.requests) == 1, "hidden SDK retries would burn quota"


@pytest.mark.parametrize("name", MAKERS)
async def test_client_errors_are_permanent(name: str) -> None:
    with pytest.raises(ProviderError) as err:
        await call(name, Server({"error": {"message": "bad", "code": 400}}, 400))
    assert not err.value.retryable


@pytest.mark.parametrize("name", MAKERS)
async def test_timeouts_are_retryable(name: str) -> None:
    def boom(req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=req)

    with pytest.raises(ProviderError) as err:
        await call(name, boom)  # type: ignore[arg-type]
    assert err.value.retryable


@pytest.mark.parametrize("name", KEYED)
async def test_key_is_sent_as_a_header_and_never_leaks_into_errors(name: str) -> None:
    server = Server({"error": {"message": f"Incorrect API key: {KEY}", "code": 401}}, 401)
    with pytest.raises(ProviderError) as err:
        await call(name, server)
    assert KEY in " ".join(server.requests[0].headers.values())
    assert KEY not in str(server.requests[0].url)
    assert KEY not in str(err.value)
    assert KEY not in repr(MAKERS[name][0](server))


@pytest.mark.parametrize("name", MAKERS)
async def test_running_out_of_tokens_before_answering_is_an_error(name: str) -> None:
    bodies: dict[str, Any] = {
        "gemini": {"candidates": [{"content": {"role": "model"}, "finishReason": "MAX_TOKENS"}]},
        "ollama": {"message": {"content": ""}, "done_reason": "length"},
        "anthropic": CLAUDE_OK | {"content": [], "stop_reason": "max_tokens"},
    }
    chat = {"choices": [{"message": {"content": ""}, "finish_reason": "length"}]}
    with pytest.raises(ProviderError, match="max_tokens"):
        await call(name, Server(bodies.get(name, chat)))


# ------------------------------------------------------------------ OpenAI-compatible and Groq
async def test_groq_request_shape() -> None:
    server = Server(CHAT_OK)
    await call("groq", server, temperature=0.7, seed=3, max_tokens=99, reasoning="low")
    assert str(server.requests[0].url) == "https://api.groq.com/openai/v1/chat/completions"
    assert server.sent == {
        "model": "m",
        "messages": [m.model_dump() for m in TALK],
        "max_completion_tokens": 99,
        "temperature": 0.7,
        "seed": 3,
        "reasoning_effort": "low",
        "include_reasoning": False,
    }


async def test_generic_endpoint_uses_the_widely_supported_token_field() -> None:
    server = Server(CHAT_OK)
    await call("openai_compat", server, max_tokens=99)
    assert str(server.requests[0].url) == "https://example.test/v1/chat/completions"
    assert server.sent["max_tokens"] == 99


async def test_inline_thinking_is_stripped_from_the_answer() -> None:
    body = {"choices": [{"message": {"content": "<think>5? no</think>\n\nIt is 4."}}]}
    done = await call("openai_compat", Server(body))
    assert done.text == "It is 4."
    assert any("thinking" in n for n in done.notes)


async def test_short_429_is_a_retryable_rate_limit() -> None:
    body = {"error": {"message": "Rate limit reached on tokens per minute (TPM)."}}
    with pytest.raises(RateLimitedError) as err:
        await call("groq", Server(body, 429, {"retry-after": "7"}))
    assert err.value.retryable
    assert err.value.retry_after == 7


@pytest.mark.parametrize(
    ("message", "headers"),
    [
        ("Rate limit reached on requests per day (RPD): Limit 100", {"retry-after": "30"}),
        ("Rate limit reached", {"retry-after": "5400"}),
    ],
)
async def test_daily_429_is_a_hard_stop(message: str, headers: dict[str, str]) -> None:
    with pytest.raises(QuotaExhaustedError):
        await call("groq", Server({"error": {"message": message}}, 429, headers))


async def test_413_is_reported_as_too_large() -> None:
    with pytest.raises(RequestTooLargeError):
        await call("groq", Server({"error": {"message": "too big"}}, 413))


# ------------------------------------------------------------------ Gemini
async def test_gemini_request_shape() -> None:
    server = Server(GEMINI_OK)
    await call("gemini", server, seed=3, max_tokens=99, reasoning="minimal")
    assert server.requests[0].url.path.endswith("/models/m:generateContent")
    assert [c["role"] for c in server.sent["contents"]] == ["user", "model", "user"]
    assert server.sent["systemInstruction"]["parts"][0]["text"] == "Be honest."
    config = server.sent["generationConfig"]
    assert config["maxOutputTokens"] == 99
    assert config["seed"] == 3
    # The SDK chooses the spelling of the nested field; Google accepts camelCase and snake_case.
    assert list(config["thinkingConfig"].values()) == ["MINIMAL"]


def gemini_429(quota_id: str, delay: str) -> dict[str, Any]:
    base = "type.googleapis.com/google.rpc."
    return {
        "error": {
            "code": 429,
            "status": "RESOURCE_EXHAUSTED",
            "message": "You exceeded your current quota.",
            "details": [
                {"@type": base + "QuotaFailure", "violations": [{"quotaId": quota_id}]},
                {"@type": base + "RetryInfo", "retryDelay": delay},
            ],
        }
    }


async def test_gemini_per_minute_429_carries_the_server_delay() -> None:
    body = gemini_429("GenerateRequestsPerMinutePerProjectPerModel-FreeTier", "21.5s")
    with pytest.raises(RateLimitedError) as err:
        await call("gemini", Server(body, 429))
    assert err.value.retry_after == 21.5


async def test_gemini_per_day_429_is_a_hard_stop() -> None:
    body = gemini_429("GenerateRequestsPerDayPerProjectPerModel-FreeTier", "21s")
    with pytest.raises(QuotaExhaustedError):
        await call("gemini", Server(body, 429))


async def test_gemini_blocked_answer_is_a_result_not_a_crash() -> None:
    done = await call("gemini", Server({"candidates": [{"finishReason": "SAFETY"}]}))
    assert done.finish_reason == "blocked"
    assert done.text == ""


# ------------------------------------------------------------------ Ollama
async def test_ollama_request_shape() -> None:
    server = Server(OLLAMA_OK)
    await call("ollama", server, temperature=0.7, seed=3, max_tokens=99)
    assert str(server.requests[0].url) == "http://localhost:11434/api/chat"
    assert server.sent["stream"] is False
    options = server.sent["options"]
    assert (options["temperature"], options["seed"], options["num_predict"]) == (0.7, 3, 99)
    assert options["num_ctx"] >= 8192, "the small default context would silently drop early turns"


async def test_ollama_missing_model_says_how_to_fix_it() -> None:
    with pytest.raises(ProviderError, match="ollama pull m"):
        await call("ollama", Server({"error": "model 'm' not found"}, 404))


async def test_ollama_not_running_is_a_clear_permanent_error() -> None:
    def refuse(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=req)

    with pytest.raises(ProviderError, match="is Ollama running") as err:
        await call("ollama", refuse)  # type: ignore[arg-type]
    assert not err.value.retryable


# ------------------------------------------------------------------ OpenAI itself
async def test_openai_request_shape() -> None:
    server = Server(CHAT_OK)
    await call("openai", server, max_tokens=99, seed=4, reasoning="none")
    assert str(server.requests[0].url) == "https://api.openai.com/v1/chat/completions"
    assert server.sent["max_completion_tokens"] == 99
    assert "max_tokens" not in server.sent  # some models reject the old name
    assert (server.sent["seed"], server.sent["reasoning_effort"]) == (4, "none")


@pytest.mark.parametrize(
    "error",
    [
        {"code": "credit_balance_exhausted", "type": "insufficient_quota"},
        {"code": "billing_not_active"},
        {"code": "api_key_spend_limit_exceeded"},
        {"code": "project_spend_limit_exceeded"},
        {"code": "organization_spend_limit_exceeded"},
        {"code": "organization_usage_limit_exceeded"},
        {"code": None, "type": "insufficient_quota"},
    ],
)
async def test_openai_billing_errors_are_a_hard_stop(error: dict[str, Any]) -> None:
    server = Server({"error": {"message": "Check your plan.", **error}}, 429, {"retry-after": "1"})
    with pytest.raises(QuotaExhaustedError) as err:
        await call("openai", server)
    assert not err.value.retryable


async def test_openai_rate_limits_are_retried() -> None:
    body = {"error": {"message": "Slow down.", "code": "rate_limit_exceeded"}}
    with pytest.raises(RateLimitedError) as err:
        await call("openai", Server(body, 429, {"retry-after": "3"}))
    assert err.value.retryable
    assert err.value.retry_after == 3


async def test_openai_can_forbid_a_retry() -> None:
    body = {"error": {"message": "No.", "code": "rate_limit_exceeded"}}
    with pytest.raises(QuotaExhaustedError):
        await call("openai", Server(body, 429, {"x-should-retry": "false"}))
    with pytest.raises(ProviderError) as err:
        await call("openai", Server(body, 500, {"x-should-retry": "false"}))
    assert not err.value.retryable


# ------------------------------------------------------------------ Anthropic
async def test_anthropic_request_shape(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://someone-else.test")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "another-secret")
    server = Server(CLAUDE_OK)
    await call("anthropic", server, max_tokens=99, reasoning="low")
    sent = server.requests[0]
    assert str(sent.url) == "https://api.anthropic.com/v1/messages"
    assert sent.headers["authorization"] == f"Bearer {KEY}"
    assert server.sent == {
        "model": "m",
        "max_tokens": 99,
        "system": "Be honest.",
        "messages": [m.model_dump() for m in TALK[1:]],
        "output_config": {"effort": "low"},
    }


async def test_anthropic_can_switch_thinking_off() -> None:
    server = Server(CLAUDE_OK)
    await call("anthropic", server, reasoning="none")
    assert server.sent["thinking"] == {"type": "disabled"}
    assert "output_config" not in server.sent


async def test_an_anthropic_refusal_is_a_result_and_no_other_model_answers() -> None:
    server = Server(CLAUDE_OK | {"content": [], "stop_reason": "refusal"})
    done = await call("anthropic", server)
    assert (done.finish_reason, done.text) == ("blocked", "")
    assert "fallbacks" not in server.sent


@pytest.mark.parametrize(
    ("status", "error"),
    [
        (
            429,
            {
                "type": "rate_limit_error",
                "message": "You have reached your limits.",
                "details": {"error_code": "enforced_spend_limit_reached"},
            },
        ),
        (402, {"type": "billing_error", "message": "Check your payment details."}),
        (
            400,
            {
                "type": "invalid_request_error",
                "message": "You have reached your specified API usage limits.",
            },
        ),
        (
            400,
            {
                "type": "invalid_request_error",
                "message": "Your credit balance is too low to access the Anthropic API.",
            },
        ),
    ],
)
async def test_anthropic_money_errors_are_a_hard_stop(status: int, error: dict[str, Any]) -> None:
    with pytest.raises(QuotaExhaustedError) as err:
        await call("anthropic", Server({"type": "error", "error": error}, status))
    assert not err.value.retryable


async def test_anthropic_rate_limits_are_retried_after_the_delay_it_asks_for() -> None:
    error = {"type": "rate_limit_error", "message": "Too many requests per minute."}
    server = Server({"type": "error", "error": error}, 429, {"retry-after": "7"})
    with pytest.raises(RateLimitedError) as err:
        await call("anthropic", server)
    assert (err.value.retryable, err.value.retry_after) == (True, 7)
    assert len(server.requests) == 1
