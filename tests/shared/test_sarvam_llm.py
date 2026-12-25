import httpx
import pytest
from sarvamai.core.api_error import ApiError
from sarvamai.errors import PaymentRequiredError, TooManyRequestsError

from shared.errors import OutOfCreditsError, ProviderError, RateLimitedError
from shared.llm import ChatMessage
from shared.sarvam_llm import SarvamLLM
from tests.fakes.sarvam import FakeChat, FakeSarvamClient, chat_chunk, chat_response

MESSAGES = [ChatMessage(role="system", content="be brief"), ChatMessage(role="user", content="hi")]


def make_llm(chat: FakeChat) -> SarvamLLM:
    return SarvamLLM(FakeSarvamClient(chat=chat))  # type: ignore[arg-type]


async def test_complete_returns_message_text_and_passes_request() -> None:
    chat = FakeChat(result=chat_response("hello"))
    text = await make_llm(chat).complete(MESSAGES, model="sarvam-105b-conversations", max_tokens=80)

    assert text == "hello"
    call = chat.calls[0]
    assert call["model"] == "sarvam-105b-conversations"
    assert call["max_tokens"] == 80
    assert call["messages"] == [
        {"role": "system", "content": "be brief"},
        {"role": "user", "content": "hi"},
    ]
    assert "response_format" not in call


async def test_complete_with_json_schema_requests_structured_output() -> None:
    chat = FakeChat(result=chat_response('{"topic": "x"}'))
    schema = {"type": "object", "properties": {"topic": {"type": "string"}}}

    await make_llm(chat).complete(
        MESSAGES, model="sarvam-105b", max_tokens=500, json_schema=("topic", schema)
    )

    assert chat.calls[0]["response_format"] == {
        "type": "json_schema",
        "json_schema": {"name": "topic", "schema": schema},
    }


async def test_complete_with_empty_content_raises_provider_error() -> None:
    chat = FakeChat(result=chat_response(None))
    with pytest.raises(ProviderError, match="empty"):
        await make_llm(chat).complete(MESSAGES, model="sarvam-105b", max_tokens=50)


async def test_stream_yields_text_deltas_and_skips_empty_chunks() -> None:
    chunks = [chat_chunk("Hel"), chat_chunk(""), chat_chunk("lo"), chat_chunk(None)]
    chat = FakeChat(result=chunks)

    parts = [p async for p in make_llm(chat).stream(MESSAGES, model="m", max_tokens=50)]

    assert parts == ["Hel", "lo"]
    assert chat.calls[0]["stream"] is True


@pytest.mark.parametrize(
    ("sdk_error", "expected"),
    [
        (TooManyRequestsError(body={}), RateLimitedError),
        (PaymentRequiredError(body={}), OutOfCreditsError),
        (ApiError(status_code=500, body="boom"), ProviderError),
        (httpx.ConnectError("offline"), ProviderError),
    ],
)
async def test_sdk_errors_become_provider_errors(
    sdk_error: Exception, expected: type[ProviderError]
) -> None:
    llm = make_llm(FakeChat(error=sdk_error))
    with pytest.raises(expected):
        await llm.complete(MESSAGES, model="m", max_tokens=10)
    with pytest.raises(expected):
        _ = [p async for p in llm.stream(MESSAGES, model="m", max_tokens=10)]
