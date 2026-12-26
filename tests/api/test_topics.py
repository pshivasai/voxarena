from fastapi.testclient import TestClient


def test_options_list_categories_presets_and_personalities(client: TestClient) -> None:
    options = client.get("/api/options").json()

    assert [c["id"] for c in options["categories"]][:2] == ["current_affairs", "technology"]
    assert options["categories"][1]["label"] == "Technology and AI"
    assert [p["id"] for p in options["presets"]] == ["beginner", "intermediate", "advanced"]
    assert {p["id"] for p in options["personalities"]} == {
        "assertive",
        "aggressive",
        "passive",
        "neutral",
    }
    assert options["durations"] == [5, 10]
    assert options["max_agents"] == 3


def test_generate_topic(client: TestClient) -> None:
    response = client.post(
        "/api/topics/generate",
        json={"category": "technology", "difficulty": "hard", "kind": "open"},
    )

    assert response.status_code == 200
    topic = response.json()
    assert topic["title"] == "How should India prepare its workforce for AI?"
    assert topic["category"] == "technology"
    assert topic["kind"] == "open"
    assert topic["difficulty"] == "hard"


def test_generate_topic_with_unknown_category_is_422(client: TestClient) -> None:
    response = client.post(
        "/api/topics/generate", json={"category": "cooking", "difficulty": "easy", "kind": "binary"}
    )
    assert response.status_code == 422
    assert "category" in response.json()["detail"]


def test_generate_topic_validates_body(client: TestClient) -> None:
    response = client.post("/api/topics/generate", json={"category": "technology", "kind": "maybe"})
    assert response.status_code == 422
