"""
Bearer API key authentication for /api/v1/ (D-29).

The website keeps using the session cookie (D-17). The /api/v1/ views list
this class first and SessionAuthentication second, so a logged-in browser
can still try the API (for example from the Swagger page).

A request with no Authorization header is not an error here: we return
None and let the next class try. A request that does send a Bearer key
must send a valid, active one, or it gets 401.
"""

from rest_framework import authentication, exceptions

from .models import ApiKey, hash_key


class ApiKeyAuthentication(authentication.BaseAuthentication):
    keyword = "Bearer"

    def authenticate(self, request):
        header = authentication.get_authorization_header(request).split()
        if not header or header[0].lower() != self.keyword.lower().encode():
            return None  # not ours; let session auth try
        if len(header) != 2:
            raise exceptions.AuthenticationFailed("Send the header as: Authorization: Bearer <your API key>.")
        try:
            raw_key = header[1].decode()
        except UnicodeDecodeError:
            raise exceptions.AuthenticationFailed("That API key is not valid.")

        api_key = (
            ApiKey.objects.select_related("user").filter(key_hash=hash_key(raw_key)).first()
        )
        # The same message for unknown and revoked keys, so the answer does
        # not tell an attacker which keys once existed.
        if api_key is None or not api_key.is_active or not api_key.user.is_active:
            raise exceptions.AuthenticationFailed("That API key is not valid or was revoked.")

        api_key.touch()
        return (api_key.user, api_key)  # request.auth is the ApiKey

    def authenticate_header(self, request):
        # Makes DRF answer 401 with WWW-Authenticate instead of 403.
        return self.keyword
