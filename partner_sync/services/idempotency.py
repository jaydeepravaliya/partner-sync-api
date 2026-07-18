from __future__ import annotations

import hashlib
import json
from typing import Any


def hash_request(payload: dict[str, Any]) -> str:
    """A stable hash of a request body, used to detect Idempotency-Key reuse
    with a *different* body — which is a client bug, not a safe retry."""
    canonical = json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
