"""
OpenAPI schema settings (drf-spectacular).

Only /api/v1/ is public and promised to stay stable, so the schema lists
only those paths. The website's own endpoints can change at any time.
"""

from drf_spectacular.extensions import OpenApiAuthenticationExtension


def only_v1(endpoints):
    return [endpoint for endpoint in endpoints if endpoint[0].startswith("/api/v1/")]


class ApiKeyScheme(OpenApiAuthenticationExtension):
    """Shows the Authorize button in Swagger UI as a Bearer token."""

    target_class = "api.authentication.ApiKeyAuthentication"
    name = "ApiKey"

    def get_security_definition(self, auto_schema):
        return {
            "type": "http",
            "scheme": "bearer",
            "description": "An API key from the website's API keys page, such as `aip_...`.",
        }
