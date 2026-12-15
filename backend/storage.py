"""Storage adapters for Google Cloud Firestore (recipes) and Cloud Storage (images)."""

from collections import Counter
import os
from typing import Any, Optional

from models import (
    CATEGORY_LABELS,
    VALID_CATEGORIES,
    CategorySummary,
    RecipeIngredients,
    StoredRecipe,
    TagCount,
)


def image_name_to_url(image_name: Optional[str]) -> Optional[str]:
    """Convert a stored GCS object name into the public app image proxy URL."""
    if not image_name:
        return None
    return f"/api/images/{image_name.lstrip('/')}"


def doc_to_stored_recipe(doc: dict[str, Any]) -> StoredRecipe:
    """Convert a raw Firestore/memory document into a public StoredRecipe (strips deleteToken)."""
    ingredients_raw = doc.get("ingredients") or {}
    if isinstance(ingredients_raw, dict):
        ingredients = RecipeIngredients(
            fridge=list(ingredients_raw.get("fridge") or []),
            pantry=list(ingredients_raw.get("pantry") or []),
        )
    else:
        ingredients = ingredients_raw

    image_name = doc.get("imageName")
    return StoredRecipe(
        id=doc["id"],
        title=doc["title"],
        description=doc["description"],
        category=doc["category"],
        tags=list(doc.get("tags") or []),
        ingredients=ingredients,
        instructions=list(doc.get("instructions") or []),
        cookingTime=doc["cookingTime"],
        servings=int(doc["servings"]),
        auditNote=doc["auditNote"],
        imageName=image_name,
        imageUrl=image_name_to_url(image_name),
        imagePrompt=doc["imagePrompt"],
        createdAt=doc["createdAt"],
    )


def _matches_query(doc: dict[str, Any], query_lower: str) -> bool:
    """Return True if query matches title, description, category, tags, or ingredients."""
    if query_lower in (doc.get("title") or "").lower():
        return True
    if query_lower in (doc.get("description") or "").lower():
        return True
    if query_lower in (doc.get("category") or "").lower():
        return True
    for tag in doc.get("tags") or []:
        if query_lower in tag.lower():
            return True
    ingredients = doc.get("ingredients") or {}
    for item in (ingredients.get("fridge") or []) + (ingredients.get("pantry") or []):
        if query_lower in item.lower():
            return True
    return False


def _filter_and_sort_docs(
    docs: list[dict[str, Any]],
    *,
    category: Optional[str] = None,
    tag: Optional[str] = None,
    query: Optional[str] = None,
    limit: int = 50,
) -> tuple[list[StoredRecipe], int]:
    """Filter raw recipe documents by category/tag/query and sort newest first."""
    results = list(docs)
    if category:
        cat_lower = category.strip().lower()
        results = [d for d in results if (d.get("category") or "").lower() == cat_lower]
    if tag:
        tag_lower = tag.strip().lower()
        results = [
            d
            for d in results
            if tag_lower in [t.lower() for t in (d.get("tags") or [])]
        ]
    if query and query.strip():
        q_lower = query.strip().lower()
        results = [d for d in results if _matches_query(d, q_lower)]

    results.sort(key=lambda d: d.get("createdAt") or "", reverse=True)
    total = len(results)
    sliced = [doc_to_stored_recipe(d) for d in results[:limit]]
    return sliced, total


def _compute_category_counts(docs: list[dict[str, Any]]) -> list[CategorySummary]:
    """Return all 5 fixed categories with live recipe counts."""
    counts = Counter((d.get("category") or "").lower() for d in docs)
    return [
        CategorySummary(
            name=cat,
            label=CATEGORY_LABELS[cat],
            count=counts.get(cat, 0),
        )
        for cat in VALID_CATEGORIES
    ]


def _compute_tag_counts(docs: list[dict[str, Any]], limit: int = 60) -> list[TagCount]:
    """Aggregate normalized tag frequencies sorted by descending count then alphabetically."""
    counts: Counter[str] = Counter()
    for doc in docs:
        for tag in doc.get("tags") or []:
            cleaned = tag.strip().lower()
            if cleaned:
                counts[cleaned] += 1
    ordered = sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))
    return [TagCount(tag=tag, count=count) for tag, count in ordered[:limit]]


class InMemoryRecipeRepository:
    """In-memory recipe store used for unit/integration tests and offline local dev."""

    backend_name = "memory"

    def __init__(self) -> None:
        self._docs: dict[str, dict[str, Any]] = {}

    def save(self, doc: dict[str, Any]) -> StoredRecipe:
        self._docs[doc["id"]] = dict(doc)
        return doc_to_stored_recipe(self._docs[doc["id"]])

    def get(self, recipe_id: str) -> Optional[StoredRecipe]:
        doc = self._docs.get(recipe_id)
        return doc_to_stored_recipe(doc) if doc else None

    def get_raw(self, recipe_id: str) -> Optional[dict[str, Any]]:
        doc = self._docs.get(recipe_id)
        return dict(doc) if doc else None

    def update_image(self, recipe_id: str, image_name: str) -> Optional[StoredRecipe]:
        doc = self._docs.get(recipe_id)
        if not doc:
            return None
        doc["imageName"] = image_name
        return doc_to_stored_recipe(doc)

    def delete(self, recipe_id: str) -> bool:
        return self._docs.pop(recipe_id, None) is not None

    def list_all(
        self,
        *,
        limit: int = 50,
        category: Optional[str] = None,
        tag: Optional[str] = None,
        query: Optional[str] = None,
    ) -> tuple[list[StoredRecipe], int]:
        return _filter_and_sort_docs(
            list(self._docs.values()),
            category=category,
            tag=tag,
            query=query,
            limit=limit,
        )

    def get_category_counts(self) -> list[CategorySummary]:
        return _compute_category_counts(list(self._docs.values()))

    def get_tag_counts(self, limit: int = 60) -> list[TagCount]:
        return _compute_tag_counts(list(self._docs.values()), limit=limit)


class FirestoreRecipeRepository:
    """Google Cloud Firestore recipe repository."""

    backend_name = "gcp"

    def __init__(
        self,
        *,
        project: Optional[str] = None,
        collection_name: str = "recipes",
        database: str = "(default)",
    ) -> None:
        from google.cloud import firestore

        self._client = firestore.Client(project=project or None, database=database)
        self._collection = self._client.collection(collection_name)

    def _fetch_all_docs(self, max_docs: int = 500) -> list[dict[str, Any]]:
        from google.cloud import firestore

        stream = (
            self._collection.order_by("createdAt", direction=firestore.Query.DESCENDING)
            .limit(max_docs)
            .stream()
        )
        return [snap.to_dict() for snap in stream if snap.exists]

    def save(self, doc: dict[str, Any]) -> StoredRecipe:
        self._collection.document(doc["id"]).set(doc)
        return doc_to_stored_recipe(doc)

    def get(self, recipe_id: str) -> Optional[StoredRecipe]:
        snap = self._collection.document(recipe_id).get()
        if not snap.exists:
            return None
        return doc_to_stored_recipe(snap.to_dict())

    def get_raw(self, recipe_id: str) -> Optional[dict[str, Any]]:
        snap = self._collection.document(recipe_id).get()
        if not snap.exists:
            return None
        return snap.to_dict()

    def update_image(self, recipe_id: str, image_name: str) -> Optional[StoredRecipe]:
        doc_ref = self._collection.document(recipe_id)
        snap = doc_ref.get()
        if not snap.exists:
            return None
        doc_ref.update({"imageName": image_name})
        updated = snap.to_dict()
        updated["imageName"] = image_name
        return doc_to_stored_recipe(updated)

    def delete(self, recipe_id: str) -> bool:
        doc_ref = self._collection.document(recipe_id)
        snap = doc_ref.get()
        if not snap.exists:
            return False
        doc_ref.delete()
        return True

    def list_all(
        self,
        *,
        limit: int = 50,
        category: Optional[str] = None,
        tag: Optional[str] = None,
        query: Optional[str] = None,
    ) -> tuple[list[StoredRecipe], int]:
        docs = self._fetch_all_docs()
        return _filter_and_sort_docs(
            docs,
            category=category,
            tag=tag,
            query=query,
            limit=limit,
        )

    def get_category_counts(self) -> list[CategorySummary]:
        return _compute_category_counts(self._fetch_all_docs())

    def get_tag_counts(self, limit: int = 60) -> list[TagCount]:
        return _compute_tag_counts(self._fetch_all_docs(), limit=limit)


class InMemoryImageStorage:
    """In-memory blob store used for unit/integration tests and offline local dev."""

    backend_name = "memory"

    def __init__(self) -> None:
        self._blobs: dict[str, tuple[bytes, str]] = {}

    def upload(self, image_name: str, data: bytes, content_type: str = "image/jpeg") -> str:
        self._blobs[image_name] = (data, content_type)
        return image_name

    def download(self, image_name: str) -> Optional[tuple[bytes, str]]:
        return self._blobs.get(image_name)

    def delete(self, image_name: str) -> bool:
        return self._blobs.pop(image_name, None) is not None


class GCSImageStorage:
    """Google Cloud Storage image store."""

    backend_name = "gcp"

    def __init__(self, bucket_name: str, project: Optional[str] = None) -> None:
        from google.cloud import storage

        self._client = storage.Client(project=project or None)
        self._bucket = self._client.bucket(bucket_name)

    def upload(self, image_name: str, data: bytes, content_type: str = "image/jpeg") -> str:
        blob = self._bucket.blob(image_name)
        blob.upload_from_string(data, content_type=content_type)
        return image_name

    def download(self, image_name: str) -> Optional[tuple[bytes, str]]:
        from google.api_core.exceptions import NotFound

        blob = self._bucket.blob(image_name)
        try:
            data = blob.download_as_bytes()
            content_type = blob.content_type or "image/jpeg"
            return data, content_type
        except NotFound:
            return None

    def delete(self, image_name: str) -> bool:
        from google.api_core.exceptions import NotFound

        blob = self._bucket.blob(image_name)
        try:
            blob.delete()
            return True
        except NotFound:
            return False


def create_storage_backends():
    """Create configured (RecipeRepository, ImageStorage) instances from env vars."""
    bucket_name = (os.getenv("GCS_BUCKET_NAME") or "").strip()
    mode = (os.getenv("STORAGE_BACKEND") or "").strip().lower()
    if not mode:
        mode = "gcp" if bucket_name else "memory"

    if mode == "gcp":
        if not bucket_name:
            raise RuntimeError("GCS_BUCKET_NAME must be set when STORAGE_BACKEND=gcp")
        project = os.getenv("GOOGLE_CLOUD_PROJECT")
        collection = os.getenv("FIRESTORE_COLLECTION", "recipes")
        database = os.getenv("FIRESTORE_DATABASE", "(default)")
        return (
            FirestoreRecipeRepository(
                project=project,
                collection_name=collection,
                database=database,
            ),
            GCSImageStorage(bucket_name=bucket_name, project=project),
        )

    return InMemoryRecipeRepository(), InMemoryImageStorage()
