"""Integration tests for Fridge Chef v2 FastAPI endpoints (mocked Gemini + in-memory storage)."""

import json
from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient

import main
from tests.conftest import FakeGeminiClient, MINIMAL_JPEG_BYTES, SAMPLE_RECIPE_DICT

client = TestClient(main.app)


def test_health_endpoint(fresh_storage):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "storage": "memory"}


def test_generate_and_autosave_recipe_flow(monkeypatch, fresh_storage):
    fake_client = FakeGeminiClient(text_response=json.dumps(SAMPLE_RECIPE_DICT))
    monkeypatch.setattr(main, "_create_client", lambda: fake_client)

    response = client.post(
        "/api/recipe",
        data={"ingredients_text": "spinach, 2 eggs, leftover rice"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["id"]
    assert body["title"] == SAMPLE_RECIPE_DICT["title"]
    assert body["category"] == "dinner"
    assert body["tags"] == SAMPLE_RECIPE_DICT["tags"]
    assert "removeUrl" not in body
    assert "deleteToken" not in body

    # Confirm recipe auto-saved and is visible via GET /api/recipes
    list_res = client.get("/api/recipes")
    assert list_res.status_code == 200
    listed = list_res.json()
    assert listed["total"] == 1
    assert listed["recipes"][0]["id"] == body["id"]
    assert "deleteToken" not in listed["recipes"][0]
    assert "removeUrl" not in listed["recipes"][0]


def test_recipe_photo_and_text_multimodal_flow(monkeypatch, fresh_storage):
    fake_client = FakeGeminiClient(text_response=json.dumps(SAMPLE_RECIPE_DICT))
    monkeypatch.setattr(main, "_create_client", lambda: fake_client)

    response = client.post(
        "/api/recipe",
        data={"ingredients_text": "leftover rice"},
        files={"fridge_photo": ("fridge.jpg", MINIMAL_JPEG_BYTES, "image/jpeg")},
    )
    assert response.status_code == 200

    recorded_contents = fake_client.models.calls[0]["contents"]
    parts = recorded_contents[0].parts
    assert len(parts) == 2
    assert "leftover rice" in parts[0].text
    assert parts[1].inline_data.mime_type == "image/jpeg"
    assert parts[1].inline_data.data == MINIMAL_JPEG_BYTES


def test_dish_image_persists_to_storage_and_serves_via_proxy(monkeypatch, fresh_storage):
    recipe_client = FakeGeminiClient(text_response=json.dumps(SAMPLE_RECIPE_DICT))
    monkeypatch.setattr(main, "_create_client", lambda: recipe_client)
    created = client.post("/api/recipe", data={"ingredients_text": "spinach, eggs"}).json()
    recipe_id = created["id"]

    image_client = FakeGeminiClient(image_bytes=MINIMAL_JPEG_BYTES, mime_type="image/jpeg")
    monkeypatch.setattr(main, "_create_client", lambda: image_client)
    monkeypatch.setenv("ENABLE_DISH_IMAGE", "true")

    img_res = client.post(
        "/api/dish-image",
        json={
            "recipeId": recipe_id,
            "imagePrompt": SAMPLE_RECIPE_DICT["imagePrompt"],
            "title": SAMPLE_RECIPE_DICT["title"],
        },
    )
    assert img_res.status_code == 200
    img_body = img_res.json()
    assert img_body["imageName"] == f"recipes/{recipe_id}.jpg"
    assert img_body["imageUrl"] == f"/api/images/recipes/{recipe_id}.jpg"
    assert img_body["imageDataUrl"].startswith("data:image/jpeg;base64,")

    # Verify image proxy streams the exact JPEG bytes from storage
    proxy_res = client.get(img_body["imageUrl"])
    assert proxy_res.status_code == 200
    assert proxy_res.content == MINIMAL_JPEG_BYTES
    assert proxy_res.headers["content-type"].startswith("image/jpeg")

    # Verify saved recipe now references imageName and imageUrl
    detail_res = client.get(f"/api/recipes/{recipe_id}")
    assert detail_res.status_code == 200
    assert detail_res.json()["imageName"] == f"recipes/{recipe_id}.jpg"


def test_browse_search_categories_and_tags_flow(monkeypatch, fresh_storage):
    dinner_client = FakeGeminiClient(text_response=json.dumps(SAMPLE_RECIPE_DICT))
    monkeypatch.setattr(main, "_create_client", lambda: dinner_client)
    client.post("/api/recipe", data={"ingredients_text": "spinach, eggs"})

    snack_dict = dict(
        SAMPLE_RECIPE_DICT,
        title="Crunchy Spiced Chickpea Bowl",
        category="snacks",
        tags=["high-protein", "crunchy"],
    )
    snack_client = FakeGeminiClient(text_response=json.dumps(snack_dict))
    monkeypatch.setattr(main, "_create_client", lambda: snack_client)
    client.post("/api/recipe", data={"ingredients_text": "chickpeas"})

    # Search
    search_res = client.get("/api/recipes", params={"q": "chickpea"}).json()
    assert search_res["total"] == 1
    assert search_res["recipes"][0]["title"] == "Crunchy Spiced Chickpea Bowl"

    # Filter by category
    cat_res = client.get("/api/recipes", params={"category": "dinner"}).json()
    assert cat_res["total"] == 1
    assert cat_res["recipes"][0]["category"] == "dinner"

    # Filter by tag
    tag_res = client.get("/api/recipes", params={"tag": "high-protein"}).json()
    assert tag_res["total"] == 2

    # Categories summary
    cats = {c["name"]: c["count"] for c in client.get("/api/categories").json()["categories"]}
    assert cats["dinner"] == 1
    assert cats["snacks"] == 1
    assert cats["breakfast"] == 0

    # Word cloud tags summary
    tags = client.get("/api/tags").json()["tags"]
    assert tags[0] == {"tag": "high-protein", "count": 2}


def test_admin_auth_search_single_and_bulk_delete_flow(monkeypatch, fresh_storage):
    monkeypatch.setenv("ADMIN_USERNAME", "admin")
    monkeypatch.setenv("ADMIN_PASSWORD", "strong-test-password")

    # Seed 3 recipes (with images on r1 and r2)
    admin_client = TestClient(main.app)

    r1_dict = dict(SAMPLE_RECIPE_DICT, title="Spinach Egg Skillet", category="dinner", tags=["high-protein", "spinach"])
    r2_dict = dict(SAMPLE_RECIPE_DICT, title="Berry Yogurt Bowl", category="breakfast", tags=["quick", "berries"])
    r3_dict = dict(SAMPLE_RECIPE_DICT, title="Crunchy Chickpea Snack", category="snacks", tags=["crunchy", "high-protein"])

    created_ids = []
    image_urls = {}
    for recipe_dict in (r1_dict, r2_dict, r3_dict):
        monkeypatch.setattr(main, "_create_client", lambda d=recipe_dict: FakeGeminiClient(text_response=json.dumps(d)))
        rec = admin_client.post("/api/recipe", data={"ingredients_text": "test"}).json()
        created_ids.append(rec["id"])

    monkeypatch.setattr(main, "_create_client", lambda: FakeGeminiClient(image_bytes=MINIMAL_JPEG_BYTES, mime_type="image/jpeg"))
    for rid in created_ids[:2]:
        img_res = admin_client.post(
            "/api/dish-image",
            json={"recipeId": rid, "imagePrompt": SAMPLE_RECIPE_DICT["imagePrompt"], "title": "Dish"},
        ).json()
        image_urls[rid] = img_res["imageUrl"]

    # 1. Unlisted /admin-recipe page loads, and old /remove/{id} route is gone (404)
    assert admin_client.get("/admin-recipe").status_code == 200
    assert admin_client.get(f"/remove/{created_ids[0]}").status_code == 404

    # 2. Unauthenticated admin endpoints reject with 401
    assert admin_client.get("/api/admin/me").status_code == 401
    assert admin_client.get("/api/admin/recipes").status_code == 401
    assert admin_client.delete(f"/api/admin/recipes/{created_ids[0]}").status_code == 401
    assert admin_client.post("/api/admin/recipes/bulk-delete", json={"ids": created_ids}).status_code == 401

    # 3. Wrong password returns 401
    bad_login = admin_client.post("/api/admin/login", json={"username": "admin", "password": "wrong"})
    assert bad_login.status_code == 401

    # 4. Valid login sets session cookie
    ok_login = admin_client.post("/api/admin/login", json={"username": "admin", "password": "strong-test-password"})
    assert ok_login.status_code == 200
    assert ok_login.json() == {"authenticated": True, "username": "admin"}
    assert admin_client.get("/api/admin/me").status_code == 200

    # 5. Admin search works by recipe name, category, and tag words
    by_name = admin_client.get("/api/admin/recipes", params={"q": "Berry"}).json()
    assert by_name["total"] == 1 and by_name["recipes"][0]["id"] == created_ids[1]

    by_cat = admin_client.get("/api/admin/recipes", params={"category": "snacks"}).json()
    assert by_cat["total"] == 1 and by_cat["recipes"][0]["id"] == created_ids[2]

    by_tag = admin_client.get("/api/admin/recipes", params={"q": "high-protein"}).json()
    assert by_tag["total"] == 2

    # 6. Single delete removes BOTH Firestore recipe and GCS image
    del_one = admin_client.delete(f"/api/admin/recipes/{created_ids[0]}")
    assert del_one.status_code == 200
    assert del_one.json() == {"deleted": True, "id": created_ids[0], "imageDeleted": True}
    assert admin_client.get(f"/api/recipes/{created_ids[0]}").status_code == 404
    assert admin_client.get(image_urls[created_ids[0]]).status_code == 404

    # 7. Bulk delete removes multiple recipes + images and reports notFoundIds
    bulk_res = admin_client.post(
        "/api/admin/recipes/bulk-delete",
        json={"ids": [created_ids[1], created_ids[2], "nonexistent-id"]},
    )
    assert bulk_res.status_code == 200
    assert bulk_res.json() == {
        "deletedIds": [created_ids[1], created_ids[2]],
        "imagesDeleted": 1,  # r2 had image, r3 did not
        "notFoundIds": ["nonexistent-id"],
    }
    assert admin_client.get(image_urls[created_ids[1]]).status_code == 404
    assert admin_client.get("/api/recipes").json()["total"] == 0

    # 8. Logout revokes admin session
    assert admin_client.post("/api/admin/logout").status_code == 200
    assert admin_client.get("/api/admin/me").status_code == 401


def test_recipe_unreadable_photo_returns_422_and_saves_nothing(monkeypatch, fresh_storage):
    unreadable_payload = json.dumps(
        {"unreadable": True, "reason": "I can't make out actual food in that photo."}
    )
    fake_client = FakeGeminiClient(text_response=unreadable_payload)
    monkeypatch.setattr(main, "_create_client", lambda: fake_client)

    response = client.post(
        "/api/recipe",
        files={"fridge_photo": ("blurry.jpg", MINIMAL_JPEG_BYTES, "image/jpeg")},
    )
    assert response.status_code == 422
    assert client.get("/api/recipes").json()["total"] == 0


def test_dish_image_quota_exhausted_returns_429(monkeypatch, fresh_storage):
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
