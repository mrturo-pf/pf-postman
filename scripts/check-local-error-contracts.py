#!/usr/bin/env python3
"""Validate expected HTTP error contracts against loopback PF services."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlparse
from urllib.request import Request, urlopen


def parse_args() -> argparse.Namespace:
    """Parse local error-contract checker arguments."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference-url", default="http://localhost:8001")
    parser.add_argument("--income-url", default="http://localhost:8000")
    parser.add_argument(
        "--user-id-env",
        default="PF_LOCAL_USER_ID",
        help="Environment variable holding the synthetic local user ID (default value: 1).",
    )
    parser.add_argument(
        "--allow-remote",
        action="store_true",
        help="Allow explicitly supplied non-loopback URLs; use only for the read-only GCP workflow.",
    )
    return parser.parse_args()


def target_url(value: str, allow_remote: bool) -> str:
    """Validate loopback targets, or explicitly approved HTTPS remote targets."""
    parsed = urlparse(value)
    if parsed.scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1", "::1"}:
        return value.rstrip("/")
    if allow_remote and parsed.scheme == "https" and parsed.hostname:
        return value.rstrip("/")
    raise ValueError("Error-contract checker accepts loopback URLs, or explicit HTTPS remote mode")


def local_user_headers(user_id: str, status: str = "ACTIVE") -> dict[str, str]:
    """Return the trusted user-context headers for direct loopback calls to income."""
    return {"X-PF-User-ID": user_id, "X-PF-User-Status": status}


def request_result(
    base_url: str,
    path: str,
    *,
    headers: dict[str, str] | None = None,
    method: str = "GET",
    body: object | None = None,
) -> tuple[int, str | None]:
    """Return an HTTP status and error `code` (when present) without printing bodies."""
    request_headers = {"Content-Type": "application/json", **(headers or {})}
    request = Request(f"{base_url}{path}", method=method, headers=request_headers)
    if body is not None:
        request.data = json.dumps(body).encode()
    try:
        with urlopen(request, timeout=15) as response:
            return response.status, None
    except HTTPError as error:
        try:
            payload = json.loads(error.read())
        except (ValueError, OSError):
            return error.code, None
        code = payload.get("code") if isinstance(payload, dict) else None
        return error.code, code if isinstance(code, str) else None


def request_status(
    base_url: str,
    path: str,
    *,
    headers: dict[str, str] | None = None,
    method: str = "GET",
    body: object | None = None,
) -> int:
    """Return an HTTP status without printing response bodies."""
    return request_result(base_url, path, headers=headers, method=method, body=body)[0]


def check_case(name: str, actual: int, expected: set[int]) -> None:
    """Fail with a concise diagnostic when a status is outside its contract."""
    if actual not in expected:
        expected_text = ", ".join(str(status) for status in sorted(expected))
        raise RuntimeError(f"{name}: expected {expected_text}, received {actual}")
    print(f"PASS {name}: HTTP {actual}")


def is_loopback(value: str) -> bool:
    """Return whether a URL targets loopback, where trusted headers are allowed."""
    return urlparse(value).hostname in {"localhost", "127.0.0.1", "::1"}


def main() -> int:
    """Run safe local error-contract cases."""
    arguments = parse_args()
    try:
        reference_url = target_url(arguments.reference_url, arguments.allow_remote)
        income_url = target_url(arguments.income_url, arguments.allow_remote)
        # Local direct calls to income bypass the gateway proxy, so they must supply the
        # trusted user-context headers themselves. Never send them to a remote target:
        # in GCP the gateway proxy derives them from a validated JWT.
        local_income = is_loopback(income_url)
        user_id = os.environ.get(arguments.user_id_env, "") or "1"
        if not user_id.isdigit() or int(user_id) < 1:
            raise ValueError(f"{arguments.user_id_env} must be a positive integer")
        income_headers = local_user_headers(user_id) if local_income else None

        check_case(
            "pf-svc-reference local request",
            request_status(reference_url, "/monetary-units"),
            {200},
        )
        check_case(
            "pf-svc-income local request with user context",
            request_status(income_url, "/payroll/employers", headers=income_headers),
            {200},
        )
        check_case(
            "pf-svc-income missing payroll",
            request_status(income_url, "/payroll/999999999", headers=income_headers),
            {404},
        )
        check_case(
            "pf-svc-income missing template",
            request_status(
                income_url, "/payroll/templates/pflocal-missing", headers=income_headers
            ),
            {404},
        )
        check_case(
            "pf-svc-income empty JSON import",
            request_status(
                income_url,
                "/payroll/import/json",
                headers=income_headers,
                method="POST",
                body={"mode": "validate", "periods": []},
            ),
            {400, 422},
        )
        if local_income:
            # Fail-closed user context; requires a pf-svc-income build with the middleware.
            check_case(
                "pf-svc-income health without user headers",
                request_status(income_url, "/health"),
                {200},
            )
            status, code = request_result(income_url, "/payroll/employers")
            check_case("pf-svc-income missing user context", status, {401})
            if code != "USER_CONTEXT_REQUIRED":
                raise RuntimeError(
                    f"pf-svc-income missing user context code: expected USER_CONTEXT_REQUIRED, received {code}"
                )
            print("PASS pf-svc-income missing user context code: USER_CONTEXT_REQUIRED")
            status, code = request_result(
                income_url, "/payroll/employers", headers=local_user_headers(user_id, "DISABLED")
            )
            check_case("pf-svc-income disabled user", status, {403})
            if code != "USER_DISABLED":
                raise RuntimeError(
                    f"pf-svc-income disabled user code: expected USER_DISABLED, received {code}"
                )
            print("PASS pf-svc-income disabled user code: USER_DISABLED")
        return 0
    except (OSError, ValueError, RuntimeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
