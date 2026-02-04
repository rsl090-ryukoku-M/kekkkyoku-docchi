# battles/recommendation.py
from __future__ import annotations

import random
from typing import Optional

from .models import Battle, Vote, User


def get_unvoted_battle(user: User) -> Optional[Battle]:
    """
    Return one Battle the user has not voted on yet, or None if none exists.

    Performance note:
    - Avoids DB-level random ordering (order_by("?")).
    - Chooses randomly in Python from candidate ids.
    """
    candidate_ids = list(
        Battle.objects.exclude(
            id__in=Vote.objects.filter(user=user).values_list("battle_id", flat=True)
        ).values_list("id", flat=True)
    )

    if not candidate_ids:
        return None

    chosen_id = random.choice(candidate_ids)
    return Battle.objects.get(id=chosen_id)
