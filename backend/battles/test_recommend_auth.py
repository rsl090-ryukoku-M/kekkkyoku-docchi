# backend/battles/test_recommend_auth.py
import pytest
from rest_framework.test import APIClient

from battles.testing_utils import create_battle


@pytest.mark.django_db
def test_recommend_requires_authentication():
    client = APIClient()
    url = "/api/battles/recommend/"

    # battleがあっても未ログインなら弾かれるべき
    create_battle(title="t1")

    res = client.get(url)

    assert res.status_code in (401, 403)
