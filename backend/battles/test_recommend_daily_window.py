# backend/battles/test_recommend_daily_window.py
import datetime as dt
from zoneinfo import ZoneInfo

import pytest
from freezegun import freeze_time
from rest_framework.test import APIClient

from django.utils.dateparse import parse_datetime
import battles.views as views
from battles.models import Vote
from battles.testing_utils import create_battle


JST = ZoneInfo("Asia/Tokyo")


@pytest.fixture
def api_client(db, django_user_model):
    user = django_user_model.objects.create_user(username="u", password="p")
    client = APIClient()
    client.force_authenticate(user=user)
    return client, user


def _set_created_at(vote: Vote, when_aware):
    Vote.objects.filter(id=vote.id).update(created_at=when_aware)


@pytest.mark.django_db
@freeze_time("2026-02-02 18:59:00+00:00")  # = 2026-02-03 03:59 JST
def test_daily_limit_before_4am_counts_from_yesterday_4am(api_client, monkeypatch):
    client, user = api_client
    monkeypatch.setattr(views, "DAILY_LIMIT", 2)

    url = "/api/battles/recommend/"
    b1 = create_battle(title="t1")
    b2 = create_battle(title="t2")

    v1 = Vote.objects.create(user=user, battle=b1, choice="A")
    v2 = Vote.objects.create(user=user, battle=b2, choice="B")

    yesterday_4_01_jst = dt.datetime(2026, 2, 2, 4, 1, tzinfo=JST).astimezone(dt.timezone.utc)
    yesterday_23_00_jst = dt.datetime(2026, 2, 2, 23, 0, tzinfo=JST).astimezone(dt.timezone.utc)

    _set_created_at(v1, yesterday_4_01_jst)
    _set_created_at(v2, yesterday_23_00_jst)

    res = client.get(url)

    assert res.status_code == 429
    assert res.data["code"] == "DAILY_LIMIT"
    assert "reset_at" in res.data


@pytest.mark.django_db
@freeze_time("2026-02-02 19:00:00+00:00")  # = 2026-02-03 04:00 JST
def test_daily_limit_resets_at_4am(api_client, monkeypatch):
    client, user = api_client
    monkeypatch.setattr(views, "DAILY_LIMIT", 1)

    url = "/api/battles/recommend/"
    b1 = create_battle(title="t1")
    b2 = create_battle(title="t2")

    old_vote = Vote.objects.create(user=user, battle=b1, choice="A")
    at_3_59_jst = dt.datetime(2026, 2, 3, 3, 59, tzinfo=JST).astimezone(dt.timezone.utc)
    _set_created_at(old_vote, at_3_59_jst)

    res = client.get(url)

    assert res.status_code == 200
    assert res.data["id"] == b2.id


@pytest.mark.django_db
@freeze_time("2026-02-02 19:00:00+00:00")  # = 2026-02-03 04:00 JST
def test_vote_at_exactly_4am_counts_in_new_window(api_client, monkeypatch):
    """
    04:00 ちょうどの票は新しい窓（start含む）としてカウントされるべき。
    """
    client, user = api_client
    monkeypatch.setattr(views, "DAILY_LIMIT", 1)

    url = "/api/battles/recommend/"
    b1 = create_battle(title="t1")
    create_battle(title="t2")

    v = Vote.objects.create(user=user, battle=b1, choice="A")

    exactly_4_00_jst = dt.datetime(2026, 2, 3, 4, 0, tzinfo=JST).astimezone(dt.timezone.utc)
    _set_created_at(v, exactly_4_00_jst)

    res = client.get(url)

    assert res.status_code == 429
    assert res.data["code"] == "DAILY_LIMIT"


@pytest.mark.django_db
@freeze_time("2026-02-02 18:59:00+00:00")  # = 2026-02-03 03:59 JST
def test_reset_at_points_to_today_4am_jst(api_client, monkeypatch):
    """
    03:59 JST 時点で DAILY_LIMIT に達した場合、reset_at は「今日の 04:00 JST」を指すべき。
    （文字列のタイムゾーン表現は問わず、時刻として一致することを保証）
    """
    client, user = api_client
    monkeypatch.setattr(views, "DAILY_LIMIT", 1)

    url = "/api/battles/recommend/"
    b1 = create_battle(title="t1")
    Vote.objects.create(user=user, battle=b1, choice="A")  # 1票で上限到達

    res = client.get(url)

    assert res.status_code == 429
    assert res.data["code"] == "DAILY_LIMIT"

    reset_at = parse_datetime(res.data["reset_at"])
    assert reset_at is not None, f"reset_at parse failed: {res.data['reset_at']}"

    reset_at_utc = reset_at.astimezone(dt.timezone.utc)

    expected_reset_jst = dt.datetime(2026, 2, 3, 4, 0, tzinfo=JST)
    expected_reset_utc = expected_reset_jst.astimezone(dt.timezone.utc)

    assert reset_at_utc == expected_reset_utc
