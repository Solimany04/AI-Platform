"""
Rate limits for /api/v1/, counted per API key (D-33).

Why per key and not per IP address: every request already says which key
sent it, and one user's runaway script should slow down only that script,
not everyone behind the same office or university network.

The counts live in the Django cache, which is Redis on the PC (D-31), so
every server process sees the same numbers. Over the limit, DRF answers
429 Too Many Requests with a Retry-After header saying how many seconds
to wait.

How DRF counts (SimpleRateThrottle): for each key it keeps the times of
the recent requests in the cache, drops the ones older than the window,
and refuses when the list is full. That is a sliding window, so a client
cannot send a double burst across a minute boundary. It reads and writes
the list in two steps, so two requests at the same instant can both slip
through; for a rate limit, being off by one now and then is fine.
"""

from rest_framework.throttling import SimpleRateThrottle

from .models import ApiKey


class ApiKeyRateThrottle(SimpleRateThrottle):
    """Every /api/v1/ request: API_RATE_LIMIT in settings."""

    scope = "api_key"

    def get_cache_key(self, request, view):
        if isinstance(request.auth, ApiKey):
            ident = f"key:{request.auth.pk}"
        elif request.user and request.user.is_authenticated:
            ident = f"user:{request.user.pk}"  # a browser session trying the API
        else:
            return None  # not logged in: the 401 comes first, nothing to count
        return self.cache_format % {"scope": self.scope, "ident": ident}


class ApiKeyJobCreateThrottle(ApiKeyRateThrottle):
    """Creating jobs has its own, lower limit: each one is work for the PC."""

    scope = "api_job_create"
