#!/usr/bin/env python3
"""Bootstrap a Google OAuth credential for the local Postman Identity Platform exchange.

The script reads client settings from the git-ignored `secrets/google-oauth.env`, opens
Google's interactive consent page, validates the returned OAuth state, and writes the
short-lived OAuth response to a git-ignored file with owner-only permissions.

It never prints client secrets, authorization codes, access tokens, refresh tokens, or
ID tokens. The saved access token can be copied locally into Postman's
`google-oauth-access-token` secret environment variable.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urlparse
from urllib.request import Request, urlopen

_DEFAULT_CONFIG = Path("secrets/google-oauth.env")
_DEFAULT_OUTPUT = Path("secrets/google-oauth-token.json")
_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
_TOKEN_URL = "https://oauth2.googleapis.com/token"
_SCOPES = "openid email profile"


def _read_config(path: Path) -> dict[str, str]:
    """Read simple KEY=VALUE settings without printing values."""
    if not path.is_file():
        raise RuntimeError(f"Missing config file: {path}")
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        values[key.strip()] = value.strip().strip("'\"")
    required = {"GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "REDIRECT_URI"}
    missing = sorted(required - values.keys())
    if missing:
        raise RuntimeError(f"Missing config keys: {', '.join(missing)}")
    return values


def _base64url(value: bytes) -> str:
    """Encode bytes without padding for OAuth PKCE."""
    return base64.urlsafe_b64encode(value).decode().rstrip("=")


def _open_browser(url: str) -> None:
    """Open the authorization URL without echoing it to logs."""
    opener = "open" if sys.platform == "darwin" else shutil.which("xdg-open")
    if not opener:
        print("Open the authorization URL shown by the next command manually.")
        print(url)
        return
    subprocess.run([opener, url], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _read_callback(state: str) -> str:
    """Read a callback URL or authorization code and validate OAuth state."""
    print("Complete Google Sign-In in the browser, then paste the full callback URL.")
    callback = input("Callback URL or code: ").strip()
    if callback.startswith("http://") or callback.startswith("https://"):
        query = parse_qs(urlparse(callback).query)
        returned_state = query.get("state", [""])[0]
        if returned_state != state:
            raise RuntimeError("OAuth state mismatch; discard the code and retry")
        error = query.get("error", [""])[0]
        if error:
            raise RuntimeError(f"Google OAuth authorization failed: {error}")
        code = query.get("code", [""])[0]
    else:
        code = callback
    if not code:
        raise RuntimeError("OAuth authorization code is empty")
    return code


def _exchange_code(config: dict[str, str], code: str, verifier: str) -> dict[str, object]:
    """Exchange the authorization code for Google OAuth tokens."""
    payload = urlencode(
        {
            "code": code,
            "client_id": config["GOOGLE_CLIENT_ID"],
            "client_secret": config["GOOGLE_CLIENT_SECRET"],
            "redirect_uri": config["REDIRECT_URI"],
            "grant_type": "authorization_code",
            "code_verifier": verifier,
        }
    ).encode()
    request = Request(
        _TOKEN_URL,
        data=payload,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=60) as response:
            result = json.loads(response.read())
    except HTTPError as error:
        error.read()
        raise RuntimeError("Google OAuth token exchange failed") from error
    except (URLError, json.JSONDecodeError) as error:
        raise RuntimeError("Google OAuth token exchange failed") from error
    if not isinstance(result, dict) or not result.get("access_token"):
        raise RuntimeError("Google OAuth response did not contain an access token")
    return result


def main() -> int:
    """Run the interactive PKCE bootstrap."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=_DEFAULT_CONFIG)
    parser.add_argument("--output", type=Path, default=_DEFAULT_OUTPUT)
    args = parser.parse_args()
    try:
        config = _read_config(args.config)
        verifier = _base64url(secrets.token_bytes(48))
        challenge = _base64url(hashlib.sha256(verifier.encode()).digest())
        state = secrets.token_urlsafe(24)
        authorization_url = _AUTH_URL + "?" + urlencode(
            {
                "client_id": config["GOOGLE_CLIENT_ID"],
                "redirect_uri": config["REDIRECT_URI"],
                "response_type": "code",
                "scope": _SCOPES,
                "access_type": "offline",
                "prompt": "consent",
                "code_challenge": challenge,
                "code_challenge_method": "S256",
                "state": state,
            }
        )
        print("Opening Google OAuth consent in the browser...")
        _open_browser(authorization_url)
        code = _read_callback(state)
        result = _exchange_code(config, code, verifier)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        os.chmod(args.output.parent, 0o700)
        args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        os.chmod(args.output, 0o600)
        expires_in = int(result.get("expires_in", 0))
        print(f"Google OAuth credential saved locally: {args.output}")
        print(f"Access token lifetime seconds: {expires_in}")
        print("Copy only access_token into Postman's google-oauth-access-token secret variable.")
        return 0
    except (OSError, RuntimeError, ValueError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
