import pytest
from django.contrib.auth import get_user_model

from battles.models import Battle, Vote, Category
from battles.utils import DAILY_LIMIT


def create_battle(*, title="t", a="A", b="B"):
    return Battle.objects.create(
        title=title,
        option_a_text=a,
        option_b_text=b,
    )


def auth_client(client, user):
    client.force_login(user)
    return client


@pytest.mark.django_db
def test_recommend_returns_404_when_no_battle_left(client):
    User = get_user_model()
    user = User.objects.create_user(username="u404", password="pass")

    client = auth_client(client, user)
    res = client.get("/api/battles/recommend/")

    assert res.status_code == 404
    body = res.json()
    assert body["code"] == "NO_BATTLE_LEFT"


@pytest.mark.django_db
def test_recommend_returns_200_when_battle_exists(client):
    User = get_user_model()
    user = User.objects.create_user(username="u200", password="pass")

    create_battle(title="t1", a="A", b="B")

    client = auth_client(client, user)
    res = client.get("/api/battles/recommend/")

    assert res.status_code == 200
    body = res.json()
    assert body["title"] == "t1"
    assert "option_a" in body
    assert "option_b" in body


@pytest.mark.django_db
def test_recommend_returns_429_when_daily_limit_reached(client):
    User = get_user_model()
    user = User.objects.create_user(username="u429", password="pass")

    battles = [create_battle(title=f"t{i}") for i in range(DAILY_LIMIT + 1)]
    for b in battles[:DAILY_LIMIT]:
        Vote.objects.create(user=user, battle=b, choice="A")

    client = auth_client(client, user)
    res = client.get("/api/battles/recommend/")

    assert res.status_code == 429
    body = res.json()
    assert body["code"] == "DAILY_LIMIT"
    assert body["limit"] == DAILY_LIMIT
    assert "reset_at" in body

def create_battle(*, title="t", a="A", b="B", category=None):
    if category is None:
        category = Category.objects.create(
            name="test",
            slug=f"cat-{title}",  # unique 回避
        )
    return Battle.objects.create(
        title=title,
        category=category,
        option_a_text=a,
        option_b_text=b,
    )
