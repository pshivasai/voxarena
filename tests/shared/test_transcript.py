from shared.transcript import Transcript, Utterance, format_for_prompt


def utt(speaker: str, start: float, end: float, text: str = "x", cut: bool = False) -> Utterance:
    return Utterance(speaker_id=speaker, text=text, start_s=start, end_s=end, interrupted=cut)


def test_recent_returns_last_n_in_order() -> None:
    t = Transcript()
    for i in range(5):
        t.add(utt("a", i, i + 1, text=str(i)))
    assert [u.text for u in t.recent(2)] == ["3", "4"]
    assert t.last() is not None and t.last().text == "4"  # type: ignore[union-attr]


def test_empty_transcript() -> None:
    t = Transcript()
    assert t.last() is None
    assert t.recent(3) == []
    assert t.last_spoke_at("a") is None
    assert t.speaking_time("a", since_s=0) == 0


def test_speaking_time_counts_only_the_window() -> None:
    t = Transcript()
    t.add(utt("a", 0, 10))
    t.add(utt("b", 10, 20))
    t.add(utt("a", 20, 25))
    assert t.speaking_time("a", since_s=5) == 10  # 5 s of the first turn + 5 s of the last
    assert t.total_speaking_time(since_s=5) == 20


def test_last_spoke_at_is_end_of_latest_turn() -> None:
    t = Transcript()
    t.add(utt("a", 0, 4))
    t.add(utt("b", 4, 9))
    t.add(utt("a", 9, 12))
    assert t.last_spoke_at("a") == 12
    assert t.last_spoke_at("c") is None


def test_format_for_prompt_uses_names_and_marks_cut_offs() -> None:
    lines = format_for_prompt(
        [utt("user", 0, 1, "Hello all"), utt("agent-1", 1, 2, "But wait", cut=True)],
        {"user": "You", "agent-1": "Dev"},
    )
    assert lines == "You: Hello all\nDev: But wait [cut off]"


def test_format_for_prompt_empty() -> None:
    assert format_for_prompt([], {}) == "(no one has spoken yet)"


def test_add_returns_index_and_replace_updates_in_place() -> None:
    t = Transcript()
    first = t.add(utt("user", 0, 2, "I thnk"))
    t.add(utt("agent-1", 2, 4, "No"))
    t.replace(first, utt("user", 0, 2, "I think"))
    assert first == 0
    assert [u.text for u in t.utterances] == ["I think", "No"]
