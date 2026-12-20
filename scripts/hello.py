"""Phase 0 smoke test: load and validate Sumo configuration without printing secrets."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.config import ConfigError, load_config  # noqa: E402


def main() -> int:
    """Load config from .env / environment and print a redacted confirmation."""
    try:
        cfg = load_config(ROOT / ".env")
    except ConfigError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print("Sumo config OK!")
    for key, value in cfg.safe_summary().items():
        print(f"  {key}: {value}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
