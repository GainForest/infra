"""Asking other machines, with a few tries each."""
import json
import time
import urllib.error
import urllib.request

AGENT = "GainForest site facts (tech@gainforest.net)"
MOST_BYTES = 20_000_000


class Gone(Exception):
    """There is nothing there, and asking again gives the same."""


class Failed(Exception):
    """No answer this time."""


def ask(url: str, body: object = None, headers: dict | None = None, method: str | None = None, tries: int = 5, wait: float = 3) -> bytes:
    """The answer to one request. What is asked too fast (429) or fails there (5xx) is asked again, a little later each time."""
    data = None if body is None else json.dumps(body).encode()
    sent = {"user-agent": AGENT, **({"content-type": "application/json"} if data else {}), **(headers or {})}
    last = "no answer"
    for turn in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=sent, method=method), timeout=120) as answer:
                got = answer.read(MOST_BYTES + 1)
                if len(got) > MOST_BYTES:
                    raise Gone("too large")
                return got
        except urllib.error.HTTPError as error:
            if error.code in (404, 410):
                raise Gone(f"HTTP {error.code}") from None
            last = f"HTTP {error.code}"
            if 400 <= error.code < 500 and error.code not in (408, 425, 429):
                break
        except OSError as error:
            last = type(error).__name__
        if turn + 1 < tries:
            time.sleep(wait * (turn + 1))
    raise Failed(last)
