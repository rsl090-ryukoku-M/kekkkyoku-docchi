from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """
    Custom User (AUTH_USER_MODEL = 'battles.User') のための最小実装。
    既存で plan / stripe_* を使っている場合は User にフィールド追加が必要。
    """
    # 既存コードで参照している可能性が高いので、無ければ追加しておく（安全側）
    plan = models.CharField(max_length=20, default="free")
    plan_expires_at = models.DateTimeField(null=True, blank=True)
    stripe_customer_id = models.CharField(max_length=255, null=True, blank=True)
    stripe_subscription_id = models.CharField(max_length=255, null=True, blank=True)


class Category(models.Model):
    name = models.CharField(max_length=50, unique=True)
    # slug が既にある前提のテストがあるので、無いならここで追加して整合させる
    slug = models.SlugField(max_length=100, unique=True)

    def __str__(self):
        return self.name


class ReasonTag(models.Model):
    name = models.CharField(max_length=50, unique=True)

    def __str__(self):
        return self.name


class Battle(models.Model):
    title = models.CharField(max_length=100)
    category = models.ForeignKey(Category, on_delete=models.CASCADE, related_name="battles")

    option_a_text = models.CharField(max_length=100)
    option_b_text = models.CharField(max_length=100)

    votes_a = models.IntegerField(default=0)
    votes_b = models.IntegerField(default=0)
    votes_total = models.IntegerField(default=0)

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title


class Vote(models.Model):
    CHOICE = (("A", "A"), ("B", "B"))

    battle = models.ForeignKey(Battle, on_delete=models.CASCADE, related_name="votes")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="votes")
    choice = models.CharField(max_length=1, choices=CHOICE)

    reason_tag = models.ForeignKey(
        "ReasonTag",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="votes",
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["battle", "user"], name="unique_vote_per_user_per_battle")
        ]

    def __str__(self):
        return f"{self.battle_id} - {self.user_id} - {self.choice}"
