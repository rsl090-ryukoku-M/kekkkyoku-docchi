import datetime
import stripe

from django.conf import settings
from django.db import transaction, IntegrityError
from django.db.models import F, FloatField, ExpressionWrapper, Case, When, Count, Q
from django.http import HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.utils import timezone
from django.utils.timezone import localtime

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, AllowAny

from .models import Battle, Vote, ReasonTag, User
from .permissions import IsPremium
from .utils import current_daily_window, DAILY_LIMIT
from .recommendation import get_unvoted_battle  # ✅ Recommend ロジック唯一の入口

stripe.api_key = getattr(settings, "STRIPE_SECRET_KEY", None)


# =========================
# Battles
# =========================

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

        # 2) 未投票 Battle を1件取得（ロジックは recommendation.py に集約）
        battle = get_unvoted_battle(user)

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


class VoteView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request):
        user = request.user

        # ✅ Vote API 直叩きでも Daily Limit を回避できないようにここでもチェック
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

        battle_id = request.data.get("battle_id")
        choice = request.data.get("choice")
        reason_tag_id = request.data.get("reason_tag_id")

        if not battle_id:
            return Response({"detail": "battle_id is required"}, status=400)
        if choice not in ["A", "B"]:
            return Response({"detail": "Invalid choice (A or B)"}, status=400)

        try:
            battle = Battle.objects.get(id=battle_id)
        except Battle.DoesNotExist:
            return Response({"detail": "Battle not found"}, status=404)

        reason_tag = None
        if reason_tag_id:
            try:
                reason_tag = ReasonTag.objects.get(id=reason_tag_id)
            except ReasonTag.DoesNotExist:
                return Response({"detail": "ReasonTag not found"}, status=404)

        # 二重投票防止（DB Unique 制約を信頼）
        try:
            vote = Vote.objects.create(
                battle=battle,
                choice=choice,
                reason_tag=reason_tag,
                user=user,
            )
        except IntegrityError:
            return Response({"detail": "You already voted for this battle"}, status=409)

        # 票加算
        if choice == "A":
            Battle.objects.filter(id=battle.id).update(
                votes_a=F("votes_a") + 1,
                votes_total=F("votes_total") + 1
            )
        else:
            Battle.objects.filter(id=battle.id).update(
                votes_b=F("votes_b") + 1,
                votes_total=F("votes_total") + 1
            )

        # 後付け理由をするなら vote_id を返す
        return Response({"status": "ok", "vote_id": vote.id})


class VoteReasonUpdateView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, vote_id):
        reason_tag_id = request.data.get("reason_tag_id")
        if not reason_tag_id:
            return Response({"detail": "reason_tag_id is required"}, status=400)

        # ✅ 自分の vote 以外は取得段階で弾く（情報漏えい & 分岐漏れ防止）
        try:
            vote = Vote.objects.get(id=vote_id, user=request.user)
        except Vote.DoesNotExist:
            return Response({"detail": "Vote not found"}, status=404)

        try:
            tag = ReasonTag.objects.get(id=reason_tag_id)
        except ReasonTag.DoesNotExist:
            return Response({"detail": "ReasonTag not found"}, status=404)

        vote.reason_tag = tag
        vote.save(update_fields=["reason_tag"])
        return Response({"status": "ok"})


class BattleResultView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, battle_id):
        try:
            battle = Battle.objects.get(id=battle_id)
        except Battle.DoesNotExist:
            return Response({"detail": "Battle not found"}, status=404)

        reasons = (
            Vote.objects
            .filter(battle_id=battle_id, reason_tag__isnull=False)
            .values("reason_tag__name")
            .annotate(count=Count("id"))
            .order_by("-count")
        )

        return Response({
            "votes_a": battle.votes_a,
            "votes_b": battle.votes_b,
            "votes_total": battle.votes_total,
            "reasons": list(reasons),
        })


class RankingView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        category_id = request.GET.get("category")
        order = request.GET.get("order", "popular")  # popular | winrate

        qs = Battle.objects.all()
        if category_id:
            qs = qs.filter(category_id=category_id)

        if order == "winrate":
            qs = qs.annotate(
                winrate=ExpressionWrapper(
                    Case(
                        When(votes_total=0, then=0.0),
                        default=F("votes_a") * 1.0 / F("votes_total"),
                        output_field=FloatField(),
                    ),
                    output_field=FloatField(),
                )
            ).filter(votes_total__gte=5).order_by("-winrate")
        else:
            qs = qs.order_by("-votes_total")

        data = [{
            "id": b.id,
            "title": b.title,
            "votes_total": b.votes_total,
            "votes_a": b.votes_a,
            "votes_b": b.votes_b,
        } for b in qs[:20]]

        return Response(data)


# =========================
# Premium Analytics
# =========================

class BattleAnalyticsView(APIView):
    permission_classes = [IsAuthenticated, IsPremium]

    def get(self, request, battle_id):
        user = request.user
        qs = Vote.objects.filter(battle_id=battle_id)

        total = qs.count()
        a = qs.filter(choice="A").count()
        b = qs.filter(choice="B").count()
        winrate_a = (a / total) if total else 0

        reasons_a = (
            qs.filter(choice="A", reason_tag__isnull=False)
            .values("reason_tag__name")
            .annotate(count=Count("id"))
            .order_by("-count")
        )
        reasons_b = (
            qs.filter(choice="B", reason_tag__isnull=False)
            .values("reason_tag__name")
            .annotate(count=Count("id"))
            .order_by("-count")
        )

        sort = request.GET.get("sort", "popular")  # popular | a_bias | b_bias

        by_reason_corr = (
            qs.filter(reason_tag__isnull=False)
            .values("reason_tag__name")
            .annotate(
                total=Count("id"),
                a_count=Count("id", filter=Q(choice="A")),
                b_count=Count("id", filter=Q(choice="B")),
            )
            .annotate(
                a_rate=ExpressionWrapper(
                    Case(
                        When(total=0, then=0.0),
                        default=F("a_count") * 1.0 / F("total"),
                        output_field=FloatField(),
                    ),
                    output_field=FloatField(),
                )
            )
        )

        if sort == "a_bias":
            by_reason_corr = by_reason_corr.order_by("-a_rate", "-total")
        elif sort == "b_bias":
            by_reason_corr = by_reason_corr.order_by("a_rate", "-total")
        else:
            by_reason_corr = by_reason_corr.order_by("-total")

        return Response({
            "battle_id": battle_id,
            "viewer_user_id": user.id,
            "viewer_plan": getattr(user, "plan", "free"),
            "votes": {"A": a, "B": b, "total": total},
            "winrate_a": winrate_a,
            "reasons": {"A": list(reasons_a), "B": list(reasons_b)},
            "reason_correlation": list(by_reason_corr),
        })


# =========================
# Stripe
# =========================

class CreateCheckoutSessionView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        if not getattr(settings, "STRIPE_SECRET_KEY", None):
            return Response({"detail": "STRIPE_SECRET_KEY is not set"}, status=500)

        user = request.user
        email = getattr(user, "email", "") or request.data.get("email") or "test@example.com"

        session = stripe.checkout.Session.create(
            mode="subscription",
            payment_method_types=["card"],
            line_items=[{
                "price_data": {
                    "currency": "jpy",
                    "product_data": {"name": "Premium Plan"},
                    "unit_amount": 39000,  # 390円
                    "recurring": {"interval": "month"},
                },
                "quantity": 1,
            }],
            success_url="http://localhost:3000/success",
            cancel_url="http://localhost:3000/cancel",
            customer_email=email,
            metadata={"user_id": str(user.id)},
        )

        return Response({"checkout_url": session.url})


@csrf_exempt
def stripe_webhook(request):
    payload = request.body
    sig_header = request.META.get("HTTP_STRIPE_SIGNATURE")
    secret = getattr(settings, "STRIPE_WEBHOOK_SECRET", "")

    if not secret:
        return HttpResponse("STRIPE_WEBHOOK_SECRET is not set", status=500)

    try:
        event = stripe.Webhook.construct_event(
            payload=payload,
            sig_header=sig_header,
            secret=secret,
        )
    except Exception:
        return HttpResponse(status=400)

    etype = event["type"]
    obj = event["data"]["object"]

    def set_user_by_subscription(sub):
        customer_id = sub.get("customer")
        sub_id = sub.get("id")
        status = sub.get("status")  # active, trialing, past_due, canceled...
        current_period_end = sub.get("current_period_end")

        if not customer_id:
            return

        user = User.objects.filter(stripe_customer_id=customer_id).first()
        if not user:
            return

        is_active = status in ("active", "trialing")

        expires_at = None
        if current_period_end:
            expires_at = timezone.make_aware(datetime.datetime.fromtimestamp(current_period_end))

        user.stripe_subscription_id = sub_id
        user.plan_expires_at = expires_at
        user.plan = "premium" if is_active else "free"
        user.save()

    # checkout完了：metadata.user_id で紐付け保存
    if etype == "checkout.session.completed":
        session = obj
        user_id = (session.get("metadata") or {}).get("user_id")
        customer_id = session.get("customer")
        subscription_id = session.get("subscription")

        if user_id:
            user = User.objects.filter(id=int(user_id)).first()
            if user:
                if customer_id:
                    user.stripe_customer_id = customer_id
                if subscription_id:
                    user.stripe_subscription_id = subscription_id
                user.plan = "premium"
                user.save()

    elif etype in ("customer.subscription.created", "customer.subscription.updated"):
        set_user_by_subscription(obj)

    elif etype == "customer.subscription.deleted":
        customer_id = obj.get("customer")
        user = User.objects.filter(stripe_customer_id=customer_id).first()
        if user:
            user.plan = "free"
            user.plan_expires_at = None
            user.stripe_subscription_id = None
            user.save()

    return HttpResponse(status=200)


# =========================
# Lists / Me
# =========================

class ReasonTagListView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        qs = ReasonTag.objects.all().order_by("id")
        return Response([{"id": t.id, "name": t.name} for t in qs])


class MeSummaryView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        qs = Vote.objects.filter(user=user)

        total = qs.count()
        a = qs.filter(choice="A").count()
        b = qs.filter(choice="B").count()

        reasons = (
            qs.filter(reason_tag__isnull=False)
            .values("reason_tag__name")
            .annotate(count=Count("id"))
            .order_by("-count")
        )

        return Response({
            "votes": {
                "total": total,
                "A": a,
                "B": b,
                "a_rate": (a / total) if total else 0,
            },
            "top_reasons": list(reasons[:10]),
        })


class MyVotesView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        limit = int(request.GET.get("limit", 50))
        limit = max(1, min(limit, 200))

        qs = (
            Vote.objects
            .select_related("battle", "battle__category", "reason_tag")
            .filter(user=user)
            .order_by("-created_at")[:limit]
        )

        data = []
        for v in qs:
            data.append({
                "id": v.id,
                "battle_id": v.battle.id,
                "battle_title": v.battle.title,
                "category": v.battle.category.name if v.battle.category_id else None,
                "choice": v.choice,
                "reason_tag": v.reason_tag.name if v.reason_tag_id else None,
                "created_at": localtime(v.created_at).isoformat(),
            })

        return Response({"items": data})


class MyAnalyticsView(APIView):
    permission_classes = [IsAuthenticated, IsPremium]

    def get(self, request):
        user = request.user
        qs = Vote.objects.filter(user=user)

        total = qs.count()
        a = qs.filter(choice="A").count()
        b = qs.filter(choice="B").count()

        reasons = (
            qs.filter(reason_tag__isnull=False)
            .values("reason_tag__name")
            .annotate(count=Count("id"))
            .order_by("-count")
        )

        return Response({
            "viewer_user_id": user.id,
            "viewer_plan": getattr(user, "plan", "free"),
            "votes": {
                "total": total,
                "A": a,
                "B": b,
                "a_rate": (a / total) if total else 0,
            },
            "top_reasons": list(reasons[:20]),
        })
