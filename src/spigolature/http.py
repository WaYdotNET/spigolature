"""One request to a web service."""

import json
import urllib.error
import urllib.request

from spigolature.errors import SourceError

TIMEOUT = 30


def post(url: str, body: dict, headers: dict[str, str]) -> dict:
    """Send JSON and return the JSON answer. The error has no header, because a header has the token."""
    content = {"Content-Type": "application/json", "Accept": "application/json", **headers}
    request = urllib.request.Request(url, data=json.dumps(body).encode(), headers=content, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        raise SourceError(f"HTTP {error.code}") from None
    except (OSError, ValueError) as error:
        raise SourceError(getattr(error, "reason", None) or type(error).__name__) from None
