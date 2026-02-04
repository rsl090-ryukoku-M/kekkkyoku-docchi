from django.urls import path, include
from .views import (
    RecommendBattleView, VoteView, VoteReasonUpdateView,
    BattleResultView, RankingView, BattleAnalyticsView,
    CreateCheckoutSessionView, stripe_webhook,
    ReasonTagListView,
    MyAnalyticsView, MyVotesView,
)

urlpatterns = [
    path("battles/recommend/", RecommendBattleView.as_view()),
    path("votes/", VoteView.as_view()),
    path("votes/<int:vote_id>/reason/", VoteReasonUpdateView.as_view()),

    path("battles/<int:battle_id>/results/", BattleResultView.as_view()),
    path("rankings/", RankingView.as_view()),
    path("battles/<int:battle_id>/analytics/", BattleAnalyticsView.as_view()),

    path("reason-tags/", ReasonTagListView.as_view()),

    path("me/analytics/", MyAnalyticsView.as_view()),
    path("me/votes/", MyVotesView.as_view()),

    path("billing/checkout/", CreateCheckoutSessionView.as_view()),
    path("billing/webhook/", stripe_webhook),
    path("auth/", include("battles.auth_urls")),
]

