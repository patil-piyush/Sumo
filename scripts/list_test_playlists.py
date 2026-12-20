"""List private test playlists created by Phase 3 eval runs for manual deletion in Spotify."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.config import ConfigError, load_config  # noqa: E402
from src.spotify import SpotifyAuth, SpotifyClient, SpotifyError, SpotifyHttpClient  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="List Sumo evaluation playlists to delete manually"
    )
    parser.add_argument(
        "--prefix",
        default="Sumo Eval:",
        help="Playlist name prefix to filter (also matches 'Sumo Phase 1 Verify')",
    )
    args = parser.parse_args(argv)

    try:
        cfg = load_config(ROOT / ".env")
    except ConfigError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    auth = SpotifyAuth(client_id=cfg.spotify_client_id, redirect_uri=cfg.spotify_redirect_uri)
    spotify = SpotifyClient(SpotifyHttpClient(auth))
    matches: list[tuple[str, str, str | None]] = []
    offset = 0
    try:
        while True:
            page = spotify.list_playlists(limit=50, offset=offset)
            for pl in page.items:
                if pl.name.startswith(args.prefix) or pl.name.startswith("Sumo Phase 1 Verify"):
                    matches.append((pl.name, pl.id, pl.external_url))
            if not page.has_next:
                break
            offset += 50
    except SpotifyError as exc:
        print(f"ERROR [{exc.code}]: {exc.message}", file=sys.stderr)
        return 1
    finally:
        spotify.close()
        auth.close()

    if not matches:
        print(f"No playlists found matching '{args.prefix}'.")
        return 0

    print(
        "Spotify's Web API cannot hard-delete playlists. "
        "Please remove these manually in the Spotify app:"
    )
    for name, pid, url in matches:
        print(f"  - {name} | id={pid} | {url or ''}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
