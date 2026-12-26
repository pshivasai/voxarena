from voice.phrases import PhraseSplitter, split_phrases


def split_all(chunks: list[str], max_chars: int = 220) -> list[str]:
    splitter = PhraseSplitter(max_chars=max_chars)
    phrases: list[str] = []
    for chunk in chunks:
        phrases += splitter.feed(chunk)
    return phrases + splitter.flush()


def test_splits_streamed_text_into_sentences() -> None:
    chunks = ["I dis", "agree. AI cre", "ates jobs! Doesn't it? Yes"]
    assert split_all(chunks) == ["I disagree.", "AI creates jobs!", "Doesn't it?", "Yes"]


def test_waits_for_whitespace_before_emitting_a_sentence() -> None:
    splitter = PhraseSplitter()
    assert splitter.feed("It costs 3.") == []
    assert splitter.feed("5 lakh. Next") == ["It costs 3.5 lakh."]
    assert splitter.flush() == ["Next"]


def test_does_not_split_on_common_abbreviations() -> None:
    text = "Dr. Rao said the U.S. and India, e.g. Bengaluru, lead. Agreed."
    assert split_all([text]) == [
        "Dr. Rao said the U.S. and India, e.g. Bengaluru, lead.",
        "Agreed.",
    ]


def test_long_run_without_punctuation_splits_at_a_comma() -> None:
    text = "first part goes here, and then the second part keeps going on and on"
    phrases = split_all([text], max_chars=30)
    assert phrases[0] == "first part goes here,"
    assert all(len(p) <= 30 for p in phrases)
    assert " ".join(phrases) == text


def test_flush_on_empty_returns_nothing() -> None:
    assert PhraseSplitter().flush() == []
    assert split_all(["   "]) == []


def test_split_phrases_on_complete_text() -> None:
    assert split_phrases("Hello there. How are you?") == ["Hello there.", "How are you?"]
    assert split_phrases("") == []


def test_default_phrases_stay_short_for_fast_tts_and_quick_yields() -> None:
    text = (
        "Computers automated routine clerical work across offices, and those jobs never "
        "returned in equal numbers, which is exactly the pattern we see again today."
    )
    phrases = split_phrases(text)
    assert len(phrases) >= 2
    assert all(len(p) <= 80 for p in phrases)
    assert " ".join(phrases) == text


def test_long_sentence_ending_in_a_full_stop_is_still_split() -> None:
    sentence = (
        "Priya, that comparison fails because computers augmented existing roles, "
        "whereas generative AI automates cognitive tasks entirely. Next point."
    )
    phrases = split_phrases(sentence)
    assert len(phrases) >= 2
    assert all(len(p) <= 80 for p in phrases)


def test_first_phrase_can_be_kept_extra_short() -> None:
    text = "Priya, that comparison fails because computers augmented existing roles. Next point."
    phrases = split_phrases(text, first_max_chars=40)
    assert phrases[0] == "Priya,"
    assert phrases[-1] == "Next point."
    assert " ".join(phrases) == text


def test_sentence_ending_just_past_the_limit_is_not_split_into_a_tiny_tail() -> None:
    sentence = (
        "The net displacement will be far larger than the clerical roles computers eliminated."
    )
    assert 80 < len(sentence) <= 105
    assert split_phrases(sentence + " Next.") == [sentence, "Next."]
