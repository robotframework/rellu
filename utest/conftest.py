from typing import Any

import pytest

# Response headers that change on every request or say nothing about the API
# behaviour under test. Dropping them keeps re-recorded cassettes diffable.
NOISY_RESPONSE_HEADERS = {
    "access-control-allow-origin",
    "access-control-expose-headers",
    "cache-control",
    "content-security-policy",
    "date",
    "etag",
    "github-authentication-token-expiration",
    "last-modified",
    "referrer-policy",
    "server",
    "set-cookie",
    "strict-transport-security",
    "transfer-encoding",
    "vary",
    "x-accepted-oauth-scopes",
    "x-accepted-github-permissions",
    "x-content-type-options",
    "x-frame-options",
    "x-github-api-version-selected",
    "x-github-media-type",
    "x-github-request-id",
    "x-oauth-scopes",
    "x-oauth-client-id",
    "x-ratelimit-limit",
    "x-ratelimit-remaining",
    "x-ratelimit-reset",
    "x-ratelimit-resource",
    "x-ratelimit-used",
    "x-xss-protection",
}


def drop_noisy_headers(response: dict[str, Any]) -> dict[str, Any]:
    response["headers"] = {
        name: value
        for name, value in response["headers"].items()
        if name.lower() not in NOISY_RESPONSE_HEADERS
    }
    return response


@pytest.fixture(scope="module")
def vcr_config() -> dict[str, Any]:
    return {
        "filter_headers": ["authorization"],
        "before_record_response": drop_noisy_headers,
    }
