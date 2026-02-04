from datetime import timedelta
from django.utils import timezone

RESET_HOUR = 4  # JST 4:00
DAILY_LIMIT = 20

def current_daily_window(now=None):
    """
    4:00を境界とする “今日” の開始・終了 (timezone-aware)
    例: 2026-02-02 03:59 は前日扱い
    """
    if now is None:
        now = timezone.localtime()  # settings.TIME_ZONE を反映

    start = now.replace(hour=RESET_HOUR, minute=0, second=0, microsecond=0)
    if now < start:
        start = start - timedelta(days=1)

    end = start + timedelta(days=1)
    return start, end
