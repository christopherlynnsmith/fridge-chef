"""Unit tests for InMemoryRecipeRepository filtering, counts, and updates."""

from storage import InMemoryRecipeRepository


def _make_doc(
    recipe_id: str,
    *,
    title: str,
    category: str,
    tags: list[str],
    created_at: str,
    fridge: list[str],
):
    return {
        "id": recipe_id,
        "title": title,
        "description": f"Balanced budget recipe: {title}.",
        "category": category,
        "tags": tags,
        "ingredients": {"fridge": fridge, "pantry": ["1/2 tsp salt"]},
        "instructions": ["Cook ingredients in pan."],
        "cookingTime": "15 min",
        "servings": 2,
        "auditNote": "High protein and zero food waste.",
        "imageName": None,
        "imagePrompt": "Natural light overhead photo of the plated dish.",
        "deleteToken": f"secret-{recipe_id}",
        "createdAt": created_at,
    }


def test_repository_save_get_update_image_and_delete():
    repo = InMemoryRecipeRepository()
    saved = repo.save(
        _make_doc(
            "r1",
            title="Spinach Egg Skillet",
            category="dinner",
            tags=["high-protein", "spinach"],
            created_at="2026-12-15T10:00:00Z",
            fridge=["2 cups spinach", "2 eggs"],
        )
    )
    assert saved.id == "r1"
    assert saved.imageName is None
    assert "deleteToken" not in saved.model_dump()

    updated = repo.update_image("r1", "recipes/r1.jpg")
    assert updated is not None
    assert updated.imageName == "recipes/r1.jpg"
    assert updated.imageUrl == "/api/images/recipes/r1.jpg"

    assert repo.delete("r1") is True
    assert repo.get("r1") is None


def test_repository_filters_by_category_tag_and_query():
    repo = InMemoryRecipeRepository()
    repo.save(
        _make_doc(
            "r1",
            title="Oat & Yogurt Bowl",
            category="breakfast",
            tags=["high-fiber", "no-cook"],
            created_at="2026-12-15T08:00:00Z",
            fridge=["plain yogurt", "rolled oats"],
        )
    )
    repo.save(
        _make_doc(
            "r2",
            title="Spiced Chickpea Skillet",
            category="dinner",
            tags=["high-protein", "one-pan"],
            created_at="2026-12-15T18:00:00Z",
            fridge=["canned chickpeas", "spinach"],
        )
    )

    by_cat, total_cat = repo.list_all(category="breakfast")
    assert total_cat == 1
    assert by_cat[0].id == "r1"

    by_tag, total_tag = repo.list_all(tag="one-pan")
    assert total_tag == 1
    assert by_tag[0].id == "r2"

    by_query, total_q = repo.list_all(query="spinach")
    assert total_q == 1
    assert by_query[0].id == "r2"

    all_items, total_all = repo.list_all()
    assert total_all == 2
    assert [r.id for r in all_items] == ["r2", "r1"]  # newest first


def test_repository_category_and_tag_counts():
    repo = InMemoryRecipeRepository()
    repo.save(
        _make_doc(
            "r1",
            title="Egg Scramble",
            category="breakfast",
            tags=["high-protein", "quick"],
            created_at="2026-12-15T08:00:00Z",
            fridge=["2 eggs"],
        )
    )
    repo.save(
        _make_doc(
            "r2",
            title="Tofu Bowl",
            category="dinner",
            tags=["high-protein", "tofu"],
            created_at="2026-12-15T18:00:00Z",
            fridge=["firm tofu"],
        )
    )

    cats = {c.name: c.count for c in repo.get_category_counts()}
    assert cats == {
        "breakfast": 1,
        "lunch": 0,
        "dinner": 1,
        "snacks": 0,
        "desserts": 0,
    }

    tags = repo.get_tag_counts()
    assert tags[0].tag == "high-protein"
    assert tags[0].count == 2
    assert {t.tag for t in tags} == {"high-protein", "quick", "tofu"}
