"""Cleans model output into words an agent can say aloud."""


def clean_spoken(text: str, speaker_name: str) -> str:
    text = text.strip().strip('"').strip()
    prefix = f"{speaker_name}:"
    if text.lower().startswith(prefix.lower()):
        text = text[len(prefix) :].strip().strip('"').strip()
    return text
