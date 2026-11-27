"""
The demo account is read-only (D-24). Recruiters log in with a public
password, so it must not be able to submit jobs, upload scripts, add bots
or pair a PC. This rule is in REST_FRAMEWORK's default permissions, so it
covers every API view that does not set its own permission_classes.
"""

from rest_framework.permissions import SAFE_METHODS, BasePermission


class DemoIsReadOnly(BasePermission):
    message = "The demo account can only look around. Create your own account to try this."

    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        return not getattr(request.user, "is_demo", False)
