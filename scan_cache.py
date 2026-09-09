import hashlib
import re


def normalize_ingredients(ingredients_text: str) -> str:
    """توحيد نص المكونات لتجاهل الفرق في الحالة والمسافات وترتيب المكونات."""
    parts = [part.strip().lower() for part in ingredients_text.split(",") if part.strip()]
    parts.sort()
    normalized = ", ".join(parts)
    return re.sub(r"\s+", " ", normalized).strip()


def build_ingredients_hash(
    ingredients_text: str,
    skin_type: str,
    dialect_bucket: str = "",
    sensitivity_level: str = "",
) -> str:
    """مفتاح كاش فريد يجمع المكونات + نوع البشرة + الحساسية + لهجة الرد.

    dialect_bucket يمنع خلط نتيجة مُولّدة بلهجة مصرية مع نتيجة أخرى بالفصحى
    (أو بلغة مختلفة) لنفس المنتج عبر مستخدمات مختلفات.
    sensitivity_level يمنع مشاركة نتيجة مستخدمة عادية مع مستخدمة حساسة جدًا.
    """
    normalized_ingredients = normalize_ingredients(ingredients_text)
    cache_key = (
        f"{normalized_ingredients}|{skin_type.strip().lower()}|"
        f"{dialect_bucket.strip().lower()}|"
        f"{sensitivity_level.strip().lower()}"
    )
    return hashlib.sha256(cache_key.encode("utf-8")).hexdigest()
