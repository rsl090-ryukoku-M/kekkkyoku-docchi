# battles/auth_urls.py
from django.urls import path
from .auth_views import login_view, logout_view, me_view
from django.views.decorators.http import require_POST

urlpatterns = [
    path("login/", login_view),
    path("logout/", logout_view),
    path("me/", me_view),
]

def logout_view(request):
    logout(request)
    return JsonResponse({"ok": True})

def me_view(request):
    if not request.user.is_authenticated:
        return JsonResponse({"detail": "not authenticated"}, status=401)
    u = request.user
    return JsonResponse({"id": u.id, "username": u.username, "plan": u.plan})
