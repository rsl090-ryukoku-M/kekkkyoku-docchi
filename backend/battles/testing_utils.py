# backend/battles/testing_utils.py
from __future__ import annotations

import uuid
from typing import Optional

from battles.models import Battle, Category


def _has_field(model, field_name: str) -> bool:
    try:
        model._meta.get_field(field_name)
        return True
    except Exception:
        return False


def create_category(*, name: str = "test", slug: Optional[str] = None) -> Category:
    """
    Category model のフィールド差異（slug有無）に耐えるテスト用ヘルパ。
    """
    kwargs = {"name": name}

    if _has_field(Category, "slug"):
        if slug is None:
            slug = f"{name}-{uuid.uuid4().hex[:8]}"
        kwargs["slug"] = slug

    return Category.objects.create(**kwargs)


def create_battle(*, title: str = "t", a: str = "A", b: str = "B", category: Optional[Category] = None) -> Battle:
    """
    Battle.category が NOT NULL 前提でも必ず作れるようにする。
    """
    if category is None:
        category = create_category(name=f"cat-{title}")

    kwargs = {
        "title": title,
        "option_a_text": a,
        "option_b_text": b,
    }

    # Battle に category がある前提で入れる（ほぼ確実にある）
    if _has_field(Battle, "category"):
        kwargs["category"] = category

    return Battle.objects.create(**kwargs)
