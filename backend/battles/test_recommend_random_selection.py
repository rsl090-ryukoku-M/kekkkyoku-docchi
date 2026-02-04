import random

import pytest
from django.contrib.auth import get_user_model

from battles.models import Battle, Category


def create_battle(*, title="t", a="A", b="B", category=None):
    if category is None:
        category = Category.objects.create(
            name="test",
            slug=f"cat-{title}",
        )
    return Battle.objects.create(
        title=title,
        category=category,
        option_a_text=a,
        option_b_text=b,
    )


@pytest.mark.django_db
def test_recommend_returns_one_of_candidates(client):
    User = get_user_model()
    user = User.objects.create_user(username="u1", password="pw")

    b1 = create_battle(title="t1", a="a1", b="b1")
    b2 = create_battle(title="t2", a="a2", b="b2")
    b3 = create_battle(title="t3", a="a3", b="b3")

    random.seed(0)
    client.force_login(user)

    res = client.get("/api/battles/recommend/")
    assert res.status_code == 200
    body = res.json()
    assert body["id"] in {b1.id, b2.id, b3.id}
