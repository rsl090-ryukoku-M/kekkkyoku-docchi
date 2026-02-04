from rest_framework.permissions import BasePermission

class IsPremium(BasePermission):
    message = "Premium only"

    def has_permission(self, request, view):
        u = request.user
        return bool(u and u.is_authenticated and getattr(u, "plan", "free") == "premium")

