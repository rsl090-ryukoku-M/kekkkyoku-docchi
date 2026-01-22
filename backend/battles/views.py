import stripe

from django.conf import settings
from django.db import transaction
from django.db.models import (
    F, FloatField, ExpressionWrapper, Case, When, Count, Q
)
from django.http import HttpResponse
from django.views.decorators.csrf import csrf_exempt

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import AllowAny

from .models import Battle, Vote, ReasonTag, User


# Stripe 初期化
stripe.api_key = getattr(settings, "STRIPE_SECRET_KEY", None)


class RecommendBattleView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        battle = Battle.objects.order_by('?').first()
        if not battle:
            return Response({"detail": "No battle found"}, status=404)

        return Response({
            "id": battle.id,
            "title": battle.title,
            "option_a": battle.option_a_text,
            "option_b": battle.option_b_text,
        })


class VoteView(APIView):
    permission_classes = [AllowAny]

    @transaction.atomic
    def post(self, request):
        battle_id = request.data.get("battle_id")
        choice = request.data.get("choice")
        reason_tag_id = request.data.get("reason_tag_id")  # 任意

        if not battle_id:
            return Response({"detail": "battle_id is required"}, status=400)
        if choice not in ["A", "B"]:
            return Response({"detail": "Invalid choice (A or B)"}, status=400)

        battle = Battle.objects.get(id=battle_id)

        reason_tag = None
        if reason_tag_id:
            reason_tag = ReasonTag.objects.get(id=reason_tag_id)

        Vote.objects.create(
            battle=battle,
            choice=choice,
            reason_tag=reason_tag,
            user=request.user if getattr(request, "user", None) and request.user.is_authenticated else None,
        )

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

        return Response({"status": "ok"})


class BattleResultView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, battle_id):
        battle = Battle.objects.get(id=battle_id)

        # 理由タグ分布（無料でも見える簡易版）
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


# ====== Premium Analytics（開発用：user_idで判定） ======

class BattleAnalyticsView(APIView):
    permission_classes = [AllowAny]  # 開発用（後で認証必須に戻す）

    def get(self, request, battle_id):
        # 開発用：user_id をクエリで受け取る（例 ?user_id=1）
        user_id = request.GET.get("user_id")
        if not user_id:
            return Response({"detail": "user_id is required (e.g. ?user_id=1)"}, status=400)

        user = User.objects.get(id=int(user_id))
        if user.plan != "premium":
            return Response({"detail": "Premium only"}, status=403)

        qs = Vote.objects.filter(battle_id=battle_id)

        total = qs.count()
        a = qs.filter(choice="A").count()
        b = qs.filter(choice="B").count()
        winrate_a = (a / total) if total else 0

        # ① A派 / B派 の理由ランキング（分ける）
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

        # ② 理由タグごとの相関：A率（A votes / total）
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
        else:  # popular
            by_reason_corr = by_reason_corr.order_by("-total")

        return Response({
            "battle_id": battle_id,
            "viewer_user_id": int(user_id),
            "votes": {"A": a, "B": b, "total": total},
            "winrate_a": winrate_a,
            "reasons": {
                "A": list(reasons_a),
                "B": list(reasons_b),
            },
            "reason_correlation": list(by_reason_corr),
        })


# ====== Billing（Stripe Checkout + Webhook） ======

class CreateCheckoutSessionView(APIView):
    permission_classes = [AllowAny]  # まずはテスト優先。後で認証必須に戻す

    def post(self, request):
        if not getattr(settings, "STRIPE_SECRET_KEY", None):
            return Response({"detail": "STRIPE_SECRET_KEY is not set"}, status=500)

        user_id = request.data.get("user_id")
        email = request.data.get("email", "test@example.com")
        if not user_id:
            return Response({"detail": "user_id is required"}, status=400)

        # ※本番はPriceをStripe側で作って price_id を使うのがベター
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
            metadata={"user_id": str(user_id)},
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

    if event["type"] == "checkout.session.completed":
        session = event["data"]["object"]
        user_id = session.get("metadata", {}).get("user_id")
        if user_id:
            user = User.objects.get(id=int(user_id))
            user.plan = "premium"
            user.save()

    return HttpResponse(status=200)

