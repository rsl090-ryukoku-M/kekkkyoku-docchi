from django.urls import path
from .views import (
    RecommendBattleView, VoteView, BattleResultView, RankingView,
    CreateCheckoutSessionView, stripe_webhook, BattleAnalyticsView
)

urlpatterns = [
    path('battles/recommend/', RecommendBattleView.as_view()),
    path('votes/', VoteView.as_view()),
    path('battles/<int:battle_id>/results/', BattleResultView.as_view()),
    path('rankings/', RankingView.as_view()),
    path("billing/checkout/", CreateCheckoutSessionView.as_view()),
    path("billing/webhook/", stripe_webhook),
    path("battles/<int:battle_id>/analytics/", BattleAnalyticsView.as_view()),

]

