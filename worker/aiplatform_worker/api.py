"""Tiny HTTP client for the Django API, using only the standard library."""

import json
import urllib.error
import urllib.request


class ApiError(Exception):
    pass


def post_json(url: str, body: dict, timeout: float = 15) -> dict:
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as err:
        raise ApiError(_error_message(err)) from None
    except urllib.error.URLError as err:
        raise ApiError(f"Cannot reach the server: {err.reason}") from None


def _error_message(err: urllib.error.HTTPError) -> str:
    if err.code == 429:
        return "Too many attempts. Wait a minute and try again."
    try:
        body = json.loads(err.read())
    except ValueError:
        return f"Server answered {err.code}."
    # Django REST framework errors: {"field": ["message", ...]}
    messages = [m for value in body.values() for m in (value if isinstance(value, list) else [value])]
    return " ".join(str(m) for m in messages) or f"Server answered {err.code}."
