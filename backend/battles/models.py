from django.db import models
from django.contrib.auth.models import AbstractUser


class User(AbstractUser):
    PLAN_CHOICES = (
        ("free", "Free"),
        ("premium", "Premium"),
        ("creator", "Creator"),
    )
    plan = models.CharField(max_length=10, choices=PLAN_CHOICES, default="free")
    plan_expires_at = models.DateTimeField(null=True, blank=True)


class Category(models.Model):
    name = models.CharField(max_length=50)
    slug = models.SlugField(unique=True)

    def __str__(self):
        return self.name


class Battle(models.Model):
    title = models.CharField(max_length=100)
    category = models.ForeignKey(Category, on_delete=models.CASCADE)
    option_a_text = models.CharField(max_length=100)
    option_b_text = models.CharField(max_length=100)

    votes_a = models.IntegerField(default=0)
    votes_b = models.IntegerField(default=0)
    votes_total = models.IntegerField(default=0)

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.title


# ★ ここに ReasonTag を先に書く
class ReasonTag(models.Model):
    name = models.CharField(max_length=50)

    def __str__(self):
        return self.name


# ★ その後に Vote
class Vote(models.Model):
    CHOICE = (
        ("A", "A"),
        ("B", "B"),
    )

    battle = models.ForeignKey(Battle, on_delete=models.CASCADE)
    user = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL)
    choice = models.CharField(max_length=1, choices=CHOICE)
    reason_tag = models.ForeignKey(
        ReasonTag,
        null=True,
        blank=True,
        on_delete=models.SET_NULL
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.battle.title} - {self.choice}"

