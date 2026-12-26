from config.catalog import load_catalog


def test_catalog_loads_all_data_files() -> None:
    catalog = load_catalog()
    assert set(catalog.presets) == {"beginner", "intermediate", "advanced"}
    assert set(catalog.personalities) == {"assertive", "aggressive", "passive", "neutral"}
    assert "diplomatic" in catalog.styles
    assert catalog.voices.moderator.voice
    assert len(catalog.voices.agents) >= 3
    assert catalog.drafting.max_full_drafts >= 1


def test_agent_voices_are_unique_and_differ_from_moderator() -> None:
    voices = load_catalog().voices
    agent_voices = [v.voice for v in voices.agents]
    assert len(set(agent_voices)) == len(agent_voices)
    assert voices.moderator.voice not in agent_voices
