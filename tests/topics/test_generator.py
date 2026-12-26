import json
import random

import pytest

from shared.errors import ProviderError
from shared.topic import Topic
from tests.fakes.llm import FakeLLM
from topics.generator import TopicGenerator, custom_topic, list_categories


def generator(llm: FakeLLM) -> TopicGenerator:
    return TopicGenerator(llm, rng=random.Random(0))


def reply(title: str, kind: str = "binary") -> str:
    return json.dumps({"title": title, "kind": kind})


async def test_generates_topic_from_llm_json() -> None:
    llm = FakeLLM(replies=[reply("Remote work is better than office work")])

    topic = await generator(llm).generate("business", "medium", "binary")

    assert topic == Topic(
        title="Remote work is better than office work",
        category="business",
        kind="binary",
        difficulty="medium",
    )
    call = llm.calls[0]
    assert call.model == "sarvam-105b-conversations"
    assert call.json_schema is not None
    assert "Business and economics" in call.prompt
    assert "medium" in call.prompt


@pytest.mark.parametrize(
    "bad",
    [
        "...",
        '{"title": "..."}',
        "not json",
        reply("Hi"),
        reply("Discussion Topic Template"),
        reply("Topic For Group Discussion"),
    ],
)
async def test_invalid_reply_is_retried(bad: str) -> None:
    llm = FakeLLM(replies=[bad, reply("Social media does more harm than good")])

    topic = await generator(llm).generate("social", "easy", "binary")

    assert topic.title == "Social media does more harm than good"
    assert len(llm.calls) == 2


async def test_falls_back_to_curated_topic_after_repeated_failures() -> None:
    llm = FakeLLM(replies=[ProviderError("down"), "garbage", reply("...")])

    topic = await generator(llm).generate("technology", "hard", "binary")

    assert len(llm.calls) == 3
    assert topic.category == "technology"
    assert topic.kind == "binary"
    assert topic.title


async def test_open_kind_is_requested_and_kept() -> None:
    llm = FakeLLM(replies=[reply("How should cities prepare for climate change?", "open")])
    topic = await generator(llm).generate("current_affairs", "medium", "open")
    assert topic.kind == "open"
    assert "open-ended" in llm.calls[0].prompt


async def test_unknown_category_is_rejected() -> None:
    with pytest.raises(ValueError, match="category"):
        await generator(FakeLLM()).generate("cooking", "easy", "binary")


def test_categories_match_prd() -> None:
    ids = [c.id for c in list_categories()]
    assert ids == [
        "current_affairs",
        "technology",
        "business",
        "social",
        "abstract",
        "placement",
        "general",
    ]


def test_custom_topic_is_trimmed() -> None:
    topic = custom_topic("  Cricket should be an Olympic sport  ", "binary")
    assert topic.title == "Cricket should be an Olympic sport"
    assert topic.category == "custom"


@pytest.mark.parametrize("title", ["", "   ", "Hi", "x" * 201])
def test_custom_topic_length_is_validated(title: str) -> None:
    with pytest.raises(ValueError):
        custom_topic(title, "open")


async def test_topic_label_prefix_is_stripped() -> None:
    llm = FakeLLM(replies=[reply("Topic 1: Remote work is better than office work")])
    topic = await generator(llm).generate("business", "medium", "binary")
    assert topic.title == "Remote work is better than office work"
