"""Generates a gitignored local .env file with a cryptographically random admin token."""

from __future__ import annotations

import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV_EXAMPLE = ROOT / ".env.example"
ENV_LOCAL = ROOT / ".env"


def main() -> None:
    if ENV_LOCAL.exists():
        print(".env already exists; remove it first if you want to regenerate.")
        return
    template = ENV_EXAMPLE.read_text(encoding="utf-8")
    token = secrets.token_urlsafe(32)
    content = template.replace(
        "STRATAFENCE_ENABLE_ADMIN_ENDPOINTS=false", "STRATAFENCE_ENABLE_ADMIN_ENDPOINTS=true"
    ).replace("STRATAFENCE_ADMIN_TOKEN=", f"STRATAFENCE_ADMIN_TOKEN={token}")
    ENV_LOCAL.write_text(content, encoding="utf-8")
    print("Created local .env with a fresh cryptographically random STRATAFENCE_ADMIN_TOKEN.")


if __name__ == "__main__":
    main()
