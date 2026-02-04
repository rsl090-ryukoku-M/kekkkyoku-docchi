# backend/battles/test_recommend_response_shape.py
import pytest
from freezegun import freeze_time

import battles.views as views
from battles.models import Vote
from battles.testing_utils import create_battle


@pytest.fixture
def api_client(db, django_user_model):
    user = django_user_model.objects.create_user(username="u", password="p")
    from rest_framework.test import APIClient

    client = APIClient()
    client.force_authenticate(user=user)
    return client, user


@pytest.mark.django_db
def test_recommend_200_shape(api_client):
    client, _user = api_client
    url = "/api/battles/recommend/"

    create_battle(title="t1")  # 未投票が1件ある状態

    res = client.get(url)

    assert res.status_code == 200
    assert set(res.data.keys()) == {"id", "title", "option_a", "option_b"}


@pytest.mark.django_db
def test_recommend_404_shape(api_client):
    client, user = api_client
    url = "/api/battles/recommend/"

    b1 = create_battle(title="t1")
    Vote.objects.create(user=user, battle=b1, choice="A")

    res = client.get(url)

    assert res.status_code == 404
    assert res.data["code"] == "NO_BATTLE_LEFT"
    assert set(res.data.keys()) == {"code", "detail"}


@pytest.mark.django_db
@freeze_time("2026-02-02 18:59:00+00:00")  # = 2026-02-03 03:59 JST
def test_recommend_429_shape(api_client, monkeypatch):
    client, user = api_client
    url = "/api/battles/recommend/"

    # 上限を1に固定（Viewモジュール変数を書き換える）
    monkeypatch.setattr(views, "DAILY_LIMIT", 1)

    b1 = create_battle(title="t1")
    Vote.objects.create(user=user, battle=b1, choice="A")  # 1票で上限到達

    res = client.get(url)

    assert res.status_code == 429
    assert res.data["code"] == "DAILY_LIMIT"
    assert set(res.data.keys()) == {"code", "detail", "limit", "reset_at"}

    # reset_at は parse できるISOであることだけ保証（TZ表現は問わない）
    from django.utils.dateparse import parse_datetime

    parsed = parse_datetime(res.data["reset_at"])
    assert parsed is not None, f"reset_at parse failed: {res.data['reset_at']}"
