"""Integration tests for Fridge Chef FastAPI endpoints (with mocked Gemini client)."""

import json

from fastapi.testclient import TestClient

import main
from tests.conftest import FakeGeminiClient, MINIMAL_JPEG_BYTES, SAMPLE_RECIPE_DICT

client = TestClient(main.app)


def test_health_endpoint():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_recipe_text_only_flow(monkeypatch):
    fake_client = FakeGeminiClient(text_response=json.dumps(SAMPLE_RECIPE_DICT))
    monkeypatch.setattr(main, "_create_client", lambda: fake_client)

    response = client.post(
        "/api/recipe",
        data={"ingredients_text": "spinach, 2 eggs, leftover rice"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["title"] == SAMPLE_RECIPE_DICT["title"]
    assert body["auditNote"] == SAMPLE_RECIPE_DICT["auditNote"]
    assert len(body["fridgeIngredients"]) == 3
    assert len(body["pantryIngredients"]) == 3
    assert len(body["steps"]) == 3
    assert body["imagePrompt"] == SAMPLE_RECIPE_DICT["imagePrompt"]
    assert len(fake_client.models.calls) == 1


def test_recipe_photo_and_text_flow(monkeypatch):
    fake_client = FakeGeminiClient(text_response=json.dumps(SAMPLE_RECIPE_DICT))
    monkeypatch.setattr(main, "_create_client", lambda: fake_client)

    response = client.post(
        "/api/recipe",
        data={"ingredients_text": "leftover rice"},
        files={"fridge_photo": ("fridge.jpg", MINIMAL_JPEG_BYTES, "image/jpeg")},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["title"] == SAMPLE_RECIPE_DICT["title"]

    # Confirm multimodal parts (text + image bytes) were passed to Gemini
    recorded_contents = fake_client.models.calls[0]["contents"]
    parts = recorded_contents[0].parts
    assert len(parts) == 2
    assert "leftover rice" in parts[0].text
    assert parts[1].inline_data.mime_type == "image/jpeg"
    assert parts[1].inline_data.data == MINIMAL_JPEG_BYTES


def test_recipe_unreadable_photo_returns_422(monkeypatch):
    unreadable_payload = json.dumps(
        {
            "unreadable": True,
            "reason": "I can't make out actual food in that photo. Snap a brighter shot or type 2-3 ingredients above.",
        }
    )
    fake_client = FakeGeminiClient(text_response=unreadable_payload)
    monkeypatch.setattr(main, "_create_client", lambda: fake_client)

    response = client.post(
        "/api/recipe",
        files={"fridge_photo": ("blurry.jpg", MINIMAL_JPEG_BYTES, "image/jpeg")},
    )
    assert response.status_code == 422
    assert "food" in response.json()["detail"].lower()


def test_dish_image_flow(monkeypatch):
    fake_client = FakeGeminiClient(
        image_bytes=MINIMAL_JPEG_BYTES,
        mime_type="image/jpeg",
    )
    monkeypatch.setattr(main, "_create_client", lambda: fake_client)
    monkeypatch.setenv("ENABLE_DISH_IMAGE", "true")

    response = client.post(
        "/api/dish-image",
        json={
            "imagePrompt": SAMPLE_RECIPE_DICT["imagePrompt"],
            "title": SAMPLE_RECIPE_DICT["title"],
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["imageDataUrl"].startswith("data:image/jpeg;base64,")
    assert SAMPLE_RECIPE_DICT["title"] in body["altText"]
    assert len(fake_client.models.calls) == 1


def test_dish_image_quota_exhausted_returns_429(monkeypatch):
    class QuotaErrorClient:
        class models:
            @staticmethod
            def generate_content(**kwargs):
                raise RuntimeError("429 RESOURCE_EXHAUSTED: Free Tier limit: 0")

    monkeypatch.setattr(main, "_create_client", lambda: QuotaErrorClient())
    monkeypatch.setenv("ENABLE_DISH_IMAGE", "true")

    response = client.post(
        "/api/dish-image",
        json={
            "imagePrompt": SAMPLE_RECIPE_DICT["imagePrompt"],
            "title": SAMPLE_RECIPE_DICT["title"],
        },
    )
    assert response.status_code == 429
    assert "quota" in response.json()["detail"].lower()
