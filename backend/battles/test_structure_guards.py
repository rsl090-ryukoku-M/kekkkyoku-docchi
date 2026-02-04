# backend/battles/test_structure_guards.py
import inspect
import os
import pathlib
import re

import pytest

from battles import views


def _extract_class_block(source: str, class_name: str) -> str:
    """
    Extract the source block of a top-level class definition.

    We avoid AST to keep it simple and robust across small formatting changes.
    Assumes the class is defined at top-level (no nested class).
    """
    m = re.search(rf"^class\s+{re.escape(class_name)}\b.*:\s*$", source, flags=re.M)
    if not m:
        raise AssertionError(f"Class '{class_name}' not found in {views.__file__}")

    start = m.start()
    rest = source[start:]

    # Next top-level class starts at beginning of line: ^class ...
    m2 = re.search(r"^class\s+\w+\b.*:\s*$", rest[m.end() - start :], flags=re.M)
    if not m2:
        return rest  # until EOF

    cut = (m.end() - start) + m2.start()
    return rest[:cut]


def _count_method_defs(class_block: str, method_name: str) -> int:
    """
    Count method definitions inside the class block.
    Matches lines like: '    def get(' (4 spaces indent).
    """
    pattern = rf"^\s{{4}}def\s+{re.escape(method_name)}\s*\("
    return len(re.findall(pattern, class_block, flags=re.M))


@pytest.mark.unit
def test_recommend_view_get_is_defined_exactly_once():
    """
    Regression guard:
    - Python allows silent overwrite of duplicated function definitions.
    - If 'def get' appears twice in RecommendBattleView, only the last one runs.
    This test makes that accident impossible to miss.
    """
    path = views.__file__
    assert os.path.exists(path), f"views.py not found at: {path}"

    with open(path, "r", encoding="utf-8") as f:
        source = f.read()

    block = _extract_class_block(source, "RecommendBattleView")
    n = _count_method_defs(block, "get")

    assert n == 1, (
        "RecommendBattleView.get() must be defined exactly once. "
        f"Found {n} definitions in {path}. "
        "Duplicated 'def get' silently overwrites earlier ones in Python."
    )


@pytest.mark.unit
def test_recommend_view_uses_recommendation_module_and_avoids_db_random():
    """
    Regression guard:
    - Recommend logic must go through battles/recommendation.py
    - DB random ordering (order_by('?')) is forbidden for performance reasons
    """
    src = inspect.getsource(views.RecommendBattleView.get)

    assert "get_unvoted_battle" in src, (
        "RecommendBattleView.get must call get_unvoted_battle(user) "
        "from battles/recommendation.py (single entry point rule)."
    )

    forbidden = ['order_by("?")', "order_by('?')"]
    assert not any(x in src for x in forbidden), (
        "DB random ordering is forbidden in RecommendBattleView.get "
        "(order_by('?') is a performance landmine)."
    )


@pytest.mark.unit
def test_recommendation_module_avoids_db_random():
    """
    Extra safety: recommendation module must not use order_by('?') either.
    """
    from battles import recommendation  # noqa: WPS433

    src = inspect.getsource(recommendation.get_unvoted_battle)
    forbidden = ['order_by("?")', "order_by('?')"]
    assert not any(x in src for x in forbidden), (
        "battles/recommendation.py must avoid order_by('?') for performance."
    )


@pytest.mark.unit
def test_tests_are_located_in_battles_root_only():
    """
    battles/ 直下に test_*.py を置くルールを強制する。
    例:
      OK:  battles/test_recommend.py
      NG:  battles/tests/test_recommend.py
    """
    battles_dir = pathlib.Path(__file__).resolve().parent
    nested_tests_dir = battles_dir / "tests"

    if not nested_tests_dir.exists():
        return  # 無ければOK

    bad = sorted(p for p in nested_tests_dir.rglob("test_*.py"))
    assert not bad, (
        "Do not place tests under battles/tests/. "
        "Put test_*.py directly under battles/.\n"
        + "\n".join(str(p.relative_to(battles_dir)) for p in bad)
    )
