"""Phase NOW / I5 regression tests: a malformed (non-JSON) HTTP response body
must never crash a collector.

Base contract (src/collectors/base.py): "Network errors, HTTP errors,
malformed responses, and timeouts must be caught and turned into error
strings. One failing source must never stop the rest of the pipeline."

Before this fix, the following collectors called ``response.json()`` inside a
try block whose except clause only caught ``(httpx.HTTPError, RuntimeError)``
— ``json.JSONDecodeError`` (a ``ValueError`` subclass) is neither, so a
malformed-but-200-status response would propagate uncaught out of
``collect()``, violating the contract. Each test below simulates exactly that
response shape (a 200 response whose body isn't valid JSON) and asserts
``collect()`` still returns a normal ``CollectorResult`` with the failure
recorded in ``errors``, never an exception.

Collectors confirmed ALREADY safe before this fix (broad ``except Exception``
already in place) are deliberately NOT duplicated here: eures,
france_travail's search-page parsing, indeed.
"""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import httpx



def _malformed_json_response(status_code: int = 200) -> MagicMock:
    """A response that looks successful (2xx, raise_for_status is a no-op)
    but whose body is not valid JSON — exactly what a misbehaving or
    mid-incident API can return (an HTML error page served with a 200,
    a truncated body, etc.)."""
    resp = MagicMock(spec=httpx.Response)
    resp.status_code = status_code
    resp.text = "<html>not json</html>"
    resp.raise_for_status = MagicMock()
    resp.json.side_effect = json.JSONDecodeError("Expecting value", resp.text, 0)
    return resp


class TestFranceTravailTokenJsonSafety:
    """The OAuth2 token endpoint (_fetch_token) is a separate call site from
    the already-safe search-page parsing (france_travail.py:722, which
    already had its own try/except Exception)."""

    def test_malformed_token_response_is_captured_not_raised(self) -> None:
        from src.collectors.france_travail import FranceTravailCollector

        collector = FranceTravailCollector(
            config={"client_id": "id", "client_secret": "secret", "keywords": "informatique"}
        )
        with patch.object(httpx.Client, "post", return_value=_malformed_json_response()):
            result = collector.collect()
        assert result.jobs == []
        assert len(result.errors) == 1
        assert "not valid JSON" in result.errors[0] or "failed" in result.errors[0].lower()
