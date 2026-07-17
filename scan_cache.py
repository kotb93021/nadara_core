import hashlib
import re


def normalize_ingredients(ingredients_text: str) -> str:
    """توحيد نص المكونات لتجاهل الفرق في الحالة والمسافات وترتيب المكونات."""
    parts = [part.strip().lower() for part in ingredients_text.split(",") if part.strip()]
    parts.sort()
    normalized = ", ".join(parts)
    return re.sub(r"\s+", " ", normalized).strip()


def build_ingredients_hash(ingredients_text: str, skin_type: str) -> str:
    """مفتاح كاش فريد يجمع بين المكونات الموحّدة ونوع البشرة."""
    normalized_ingredients = normalize_ingredients(ingredients_text)
    cache_key = f"{normalized_ingredients}|{skin_type.strip().lower()}"
    return hashlib.sha256(cache_key.encode("utf-8")).hexdigest()
