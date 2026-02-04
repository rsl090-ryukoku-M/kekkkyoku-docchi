# backend/battles/recommendation.py
from __future__ import annotations

import random
from typing import Optional, TYPE_CHECKING

from .models import Battle, Vote

if TYPE_CHECKING:
    from django.contrib.auth.models import AbstractBaseUser


def get_unvoted_battle(user: "AbstractBaseUser") -> Optional[Battle]:
    voted_ids = Vote.objects.filter(user=user).values_list("battle_id", flat=True)

    candidate_ids = list(
        Battle.objects.exclude(id__in=voted_ids).values_list("id", flat=True)
    )
    if not candidate_ids:
        return None

    chosen_id = random.choice(candidate_ids)
    return Battle.objects.filter(id=chosen_id).first()
