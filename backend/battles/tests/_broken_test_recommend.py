import uuid

import pytest
from django.contrib.auth import get_user_model
from django.db.models.fields import NOT_PROVIDED
from rest_framework.test import APIClient

from battles.models import Battle, Vote
from battles.utils import DAILY_LIMIT


# -------------------------
# Helpers
# -------------------------

def auth_client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def _uniq(prefix="test"):
    return f"{prefix}-{uuid.uuid4().hex[:10]}"


def create_category_for_battle():
    """
    Battle.category が必須(FK)のときに、Categoryを衝突なく作る。
    - UNIQUE制約があっても落ちないようにユニークっぽい値を入れる
    - NOT NULL + default無しの「文字系」も埋める
    """
    battle_fields = {f.name: f for f in Battle._meta.fields}
    if "category" not in battle_fields:
        return None

    cat_field = battle_fields["category"]
    if not (cat_field.is_relation and cat_field.many_to_one):
        return None

    Cat = cat_field.remote_field.model
    cat_fields = list(Cat._meta.fields)
    cat_field_names = {f.name for f in cat_fields}

    seed = _uniq("cat")

    # まずは必須っぽい候補を埋める（失敗しにくい順）
    cat_kwargs = {}
    if "slug" in cat_field_names:
        cat_kwargs["slug"] = seed
    if "name" in cat_field_names:
        cat_kwargs["name"] = seed
    if "title" in cat_field_names and "name" not in cat_kwargs:
        cat_kwargs["title"] = seed

    # UNIQUEな文字フィールドは必ず埋める（衝突回避）
    for f in cat_fields:
        if f.primary_key or getattr(f, "auto_created", False):
            continue
        if f.is_relation:
            continue
        is_char = f.get_internal_type() in ("CharField", "TextField", "SlugField")
        if is_char and getattr(f, "unique", False):
            cat_kwargs.setdefault(f.name, seed)

    # NOT NULL + default無しの文字フィールドも埋める
    for f in cat_fields:
        if f.primary_key or getattr(f, "auto_created", False):
            continue
        if f.is_relation:
            continue
        is_char = f.get_internal_type() in ("CharField", "TextField", "SlugField")
        if is_char and (not getattr(f, "null", False)) and f.default is NOT_PROVIDED:
            cat_kwargs.setdefault(f.name, "test")

    return Cat.objects.create(**cat_kwargs)


def create_battle(title="t", a="A", b="B"):
    """
    Battleモデルのフィールド名差分 + category必須 に耐える作成関数。
    """
    field_names = {f.name for f in Battle._meta.get_fields()}
    kwargs = {"title": title}

    # options
    if "option_a_text" in field_names and "option_b_text" in field_names:
        kwargs.update({"option_a_text": a, "option_b_text": b})
    elif "option_a" in field_names and "option_b" in field_names:
        kwargs.update({"option_a": a, "option_b": b})
    else:
        raise AssertionError(f"Battleの選択肢フィールドが見つからない: {sorted(field_names)}")

    # category (NOT NULL対応)
    battle_fields = {f.name: f for f in Battle._meta.fields}
    if "category" in battle_fields:
        cat_field = battle_fields["category"]
        if cat_field.is_relation and cat_field.many_to_one:
            kwargs["category"] = create_category_for_battle()

    return Battle.objects.create(**kwargs)


def create_vote(user, battle, pick="A"):
    """
    Voteモデルの「どっちに投票したか」フィールド名が不明でも通す。
    """
    field_names = {f.name for f in Vote._meta.get_fields()}
    data = {"user": user, "battle": battle}

    # ありがちな文字列系
    candidates = [
        "choice",
        "selected",
        "selected_choice",
        "selected_option",
        "picked",
        "pick",
        "answer",
        "vote",
        "side",
        "option",
        "selected_side",
        "selection",
        "which",
    ]
    for name in candidates:
        if name in field_names:
            data[name] = pick
            return Vote.objects.create(**data)

    # ありがちなbool系（AならTrue）
    bool_candidates = ["is_a", "is_option_a", "choose_a", "voted_a"]
    for name in bool_candidates:
        if name in field_names:
            data[name] = (pick == "A")
            return Vote.objects.create(**data)

    raise AssertionError(
        "Voteの選択肢フィールドが特定できない。"
        f" fields={sorted(field_names)}"
    )


# -------------------------
# Tests
# -------------------------

@pytest.mark.django_db
def test_recommend_returns_404_when_no_battle_left():
    User = get_user_model()
    user = User.objects.create_user(username="u1", password="pass")

    client = auth_client(user)
    res = client.get("/api/battles/recommend/")

    assert res.status_code == 404
    assert res.json()["code"] == "NO_BATTLE_LEFT"


@pytest.mark.django_db
def test_recommend_returns_200_when_battle_exists():
    User = get_user_model()
    user = User.objects.create_user(username="u2", password="pass")

    create_battle(title="t", a="A", b="B")

    client = auth_client(user)
    res = client.get("/api/battles/recommend/")

    assert res.status_code == 200
    body = res.json()
    assert "id" in body
    assert body["title"] == "t"
    assert body["option_a"] == "A"
    assert body["option_b"] == "B"

ead
ls -la battles/tests* || true
find battles -maxdepth 2 -type f -name "test_*.py"
合計 72
合計 20
battles/test_recommend_structure.py
battles/tests/test_recommend.py
cachedir: .pytest_cache
django: version: 6.0.1, settings: config.settings (from ini)

battles/test_recommend_structure.py::test_recommend_view_has_single_get PASSED [100%]

import os, django, inspect
os.environ.setdefault("DJANGO_SETTINGS_MODULE","config.settings")
django.setup()

from battles.views import RecommendBattleView
print(inspect.getsource(RecommendBattleView))
PY
class RecommendBattleView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user

        # 1) デイリー上限チェック（JST 4:00区切り）
        start, end = current_daily_window()
        today_votes = Vote.objects.filter(
            user=user,
            created_at__gte=start,
            created_at__lt=end,
        ).count()

        if today_votes >= DAILY_LIMIT:
            return Response(
                {
                    "code": "DAILY_LIMIT",
                    "detail": "Daily limit reached",
                    "limit": DAILY_LIMIT,
                    "reset_at": end.isoformat(),
                },
                status=429,
            )

        # 2) 未投票の battle を1件返す
        voted_ids = Vote.objects.filter(user=user).values_list("battle_id", flat=True)
        battle = Battle.objects.exclude(id__in=voted_ids).order_by("?").first()

        if not battle:
            return Response(
                {"code": "NO_BATTLE_LEFT", "detail": "No battle left to recommend"},
                status=404,
            )

        return Response(
            {
                "id": battle.id,
                "title": battle.title,
                "option_a": battle.option_a_text,
                "option_b": battle.option_b_text,
            },
            status=200,
        )

     1	class RecommendBattleView(APIView):
     2	    permission_classes = [IsAuthenticated]
     3	
     4	    def get(self, request):
     5	        user = request.user
     6	
     7	        # 1) デイリー上限チェック（JST 4:00区切り）
     8	        start, end = current_daily_window()
     9	        today_votes = Vote.objects.filter(
    10	            user=user,
    11	            created_at__gte=start,
    12	            created_at__lt=end,
    13	        ).count()
    14	
    15	        if today_votes >= DAILY_LIMIT:
    16	            return Response(
    17	                {
    18	                    "code": "DAILY_LIMIT",
    19	                    "detail": "Daily limit reached",
    20	                    "limit": DAILY_LIMIT,
    21	                    "reset_at": end.isoformat(),
    22	                },
    23	                status=429,
    24	            )
    25	
    26	        # 2) 未投票の battle を1件返す
    27	        voted_ids = Vote.objects.filter(user=user).values_list("battle_id", flat=True)
    28	        battle = Battle.objects.exclude(id__in=voted_ids).order_by("?").first()
    29	
    30	        if not battle:
    31	            return Response(
    32	                {"code": "NO_BATTLE_LEFT", "detail": "No battle left to recommend"},
    33	                status=404,
    34	            )
    35	
    36	        return Response(
    37	            {
    38	                "id": battle.id,
    39	                "title": battle.title,
    40	                "option_a": battle.option_a_text,
    41	                "option_b": battle.option_b_text,
    42	            },
    43	            status=200,
    44	        )
    45	
    46	
    47	class VoteView(APIView):
    48	    permission_classes = [IsAuthenticated]
    49	
    50	    @transaction.atomic
    51	    def post(self, request):
    52	        battle_id = request.data.get("battle_id")
    53	        choice = request.data.get("choice")
    54	        reason_tag_id = request.data.get("reason_tag_id")
    55	
    56	        if not battle_id:
    57	            return Response({"detail": "battle_id is required"}, status=400)
    58	        if choice not in ["A", "B"]:
    59	            return Response({"detail": "Invalid choice (A or B)"}, status=400)
    60	
    61	        try:
    62	            battle = Battle.objects.get(id=battle_id)
    63	        except Battle.DoesNotExist:
    64	            return Response({"detail": "Battle not found"}, status=404)
    65	
    66	        reason_tag = None
    67	        if reason_tag_id:
    68	            try:
    69	                reason_tag = ReasonTag.objects.get(id=reason_tag_id)
    70	            except ReasonTag.DoesNotExist:
    71	                return Response({"detail": "ReasonTag not found"}, status=404)
    72	
    73	        # 二重投票防止（Unique制約がある想定）
    74	        try:
    75	            vote = Vote.objects.create(
    76	                battle=battle,
    77	                choice=choice,
    78	                reason_tag=reason_tag,
    79	                user=request.user,
    80	            )
    81	        except IntegrityError:
    82	            return Response({"detail": "You already voted for this battle"}, status=409)
    83	
    84	        # 票加算
    85	        if choice == "A":
    86	            Battle.objects.filter(id=battle.id).update(
    87	                votes_a=F("votes_a") + 1,
    88	                votes_total=F("votes_total") + 1
    89	            )
    90	        else:
    91	            Battle.objects.filter(id=battle.id).update(
    92	                votes_b=F("votes_b") + 1,
    93	                votes_total=F("votes_total") + 1
    94	            )
    95	
    96	        # 後付け理由をするなら vote_id を返す
    97	        return Response({"status": "ok", "vote_id": vote.id})
    98	
    99	
   100	class VoteReasonUpdateView(APIView):
   101	    permission_classes = [IsAuthenticated]
   102	
   103	    def post(self, request, vote_id):
   104	        reason_tag_id = request.data.get("reason_tag_id")
   105	        if not reason_tag_id:
   106	            return Response({"detail": "reason_tag_id is required"}, status=400)
   107	
   108	        try:
   109	            vote = Vote.objects.get(id=vote_id)
   110	        except Vote.DoesNotExist:
   111	            return Response({"detail": "Vote not found"}, status=404)
   112	
   113	        if vote.user_id != request.user.id:
   114	            return Response({"detail": "Forbidden"}, status=403)

   