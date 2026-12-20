"""CLI exerciser for Phase 1 Spotify capabilities (one subcommand per capability + `all`)."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.config import ConfigError, load_config  # noqa: E402
from src.spotify import (  # noqa: E402
    SpotifyAuth,
    SpotifyClient,
    SpotifyError,
    SpotifyHttpClient,
    TimeRange,
)


@dataclass(frozen=True)
class CheckResult:
    """Single row in the `all` capability verification table."""

    name: str
    status: str  # PASS | FAIL | SKIP
    detail: str


def _build_services() -> tuple[SpotifyAuth, SpotifyClient]:
    cfg = load_config(ROOT / ".env")
    auth = SpotifyAuth(
        client_id=cfg.spotify_client_id,
        redirect_uri=cfg.spotify_redirect_uri,
    )
    http = SpotifyHttpClient(auth)
    return auth, SpotifyClient(http)


def _run_check(name: str, fn: Callable[[], str]) -> CheckResult:
    try:
        detail = fn()
        return CheckResult(name=name, status="PASS", detail=detail)
    except SpotifyError as exc:
        return CheckResult(name=name, status="FAIL", detail=f"{exc.code}: {exc.message}")
    except Exception as exc:  # pragma: no cover - defensive CLI reporting
        return CheckResult(name=name, status="FAIL", detail=f"{type(exc).__name__}: {exc}")


def _print_table(results: list[CheckResult]) -> None:
    name_w = max(len("Capability"), *(len(r.name) for r in results))
    status_w = 6
    header = f"{'Capability':<{name_w}} | {'Status':<{status_w}} | Detail"
    print(header)
    print("-" * len(header))
    for r in results:
        print(f"{r.name:<{name_w}} | {r.status:<{status_w}} | {r.detail}")

    passed = sum(1 for r in results if r.status == "PASS")
    failed = sum(1 for r in results if r.status == "FAIL")
    skipped = sum(1 for r in results if r.status == "SKIP")
    print(f"\nSummary: {passed} passed, {failed} failed, {skipped} skipped.")


def _run_all(
    client: SpotifyClient,
    *,
    query: str,
    include_playback: bool,
    include_writes: bool,
) -> int:
    results: list[CheckResult] = []
    first_track_uri: str | None = None
    active_device_id: str | None = None

    def _devices() -> str:
        nonlocal active_device_id
        devices = client.get_devices()
        active = next((d for d in devices if d.is_active and d.id), None)
        if active is not None:
            active_device_id = active.id
        summary = ", ".join(f"{d.name} ({'active' if d.is_active else 'idle'})" for d in devices)
        return f"{len(devices)} device(s)" + (f": {summary}" if summary else "")

    def _select_device() -> str:
        device = client.select_device()
        return f"Selected {device.name} ({device.type})"

    def _playback_state() -> str:
        state = client.get_playback_state()
        if state is None:
            return "204 No active playback"
        title = state.track.name if state.track else "none"
        return f"playing={state.is_playing}, track={title}, shuffle={state.shuffle_state}"

    def _search() -> str:
        nonlocal first_track_uri
        res = client.search(query, types=("track", "artist", "album", "playlist"), limit=10)
        if res.tracks:
            first_track_uri = res.tracks[0].uri
        return (
            f"tracks={len(res.tracks)}, artists={len(res.artists)}, "
            f"albums={len(res.albums)}, playlists={len(res.playlists)}"
        )

    def _list_playlists() -> str:
        playlists = client.list_playlists(limit=10)
        return f"{len(playlists)} playlist(s)"

    def _read_playlist() -> str:
        playlists = client.list_playlists(limit=10)
        if not playlists:
            return "No playlists available to read"
        first = playlists[0]
        items = client.get_playlist_items(first.id, limit=5)
        return f"Read {len(items)} item(s) from '{first.name}'"

    def _top_tracks() -> str:
        tracks = client.get_top_tracks(limit=5)
        return f"{len(tracks)} track(s)"

    def _top_artists() -> str:
        artists = client.get_top_artists(limit=5)
        return f"{len(artists)} artist(s)"

    def _recently_played() -> str:
        items = client.get_recently_played(limit=5)
        return f"{len(items)} item(s)"

    def _is_liked() -> str:
        if not first_track_uri:
            return "Skipped check (no track URI from search)"
        liked = client.is_track_liked(first_track_uri)
        return f"liked={liked}"

    results.append(_run_check("get_devices", _devices))
    results.append(_run_check("select_device", _select_device))
    results.append(_run_check("get_playback_state", _playback_state))
    results.append(_run_check("search", _search))
    results.append(_run_check("list_playlists", _list_playlists))
    results.append(_run_check("get_playlist_items", _read_playlist))
    results.append(_run_check("get_top_tracks", _top_tracks))
    results.append(_run_check("get_top_artists", _top_artists))
    results.append(_run_check("get_recently_played", _recently_played))
    if first_track_uri:
        results.append(_run_check("is_track_liked", _is_liked))
    else:
        results.append(CheckResult("is_track_liked", "SKIP", "No track URI returned by search"))

    if include_playback:
        target = first_track_uri

        def _play() -> str:
            if not target:
                raise RuntimeError("Search returned no track URI to play.")
            client.play(uris=[target], device_id=active_device_id)
            return f"Started {target}"

        def _pause() -> str:
            client.pause(device_id=active_device_id)
            return "Paused"

        def _resume() -> str:
            client.resume(device_id=active_device_id)
            return "Resumed"

        def _next() -> str:
            client.next_track(device_id=active_device_id)
            return "Skipped next"

        def _previous() -> str:
            client.previous_track(device_id=active_device_id)
            return "Skipped previous"

        results.append(_run_check("play", _play))
        results.append(_run_check("pause", _pause))
        results.append(_run_check("resume", _resume))
        results.append(
            _run_check(
                "set_shuffle",
                lambda: f"shuffle={client.set_shuffle(False, device_id=active_device_id)}",
            )
        )
        results.append(
            _run_check(
                "set_volume",
                lambda: f"volume={client.set_volume(50, device_id=active_device_id)}%",
            )
        )
        results.append(_run_check("next_track", _next))
        results.append(_run_check("previous_track", _previous))
        if target:
            results.append(
                _run_check(
                    "queue_add",
                    lambda: f"Queued {client.queue_add(target, device_id=active_device_id)}",
                )
            )
        else:
            results.append(CheckResult("queue_add", "SKIP", "No track URI from search"))
    else:
        for cap in (
            "play",
            "pause",
            "resume",
            "set_shuffle",
            "set_volume",
            "next_track",
            "previous_track",
            "queue_add",
        ):
            results.append(CheckResult(cap, "SKIP", "Pass --include-playback to test live audio"))

    if include_writes and first_track_uri:
        uri = first_track_uri

        def _like_cycle() -> str:
            was_liked = client.is_track_liked(uri)
            client.like_track(uri)
            now_liked = client.is_track_liked(uri)
            if not was_liked:
                client.unlike_track(uri)
            return f"like ok (liked_after_save={now_liked}, restored={not was_liked})"

        def _playlist_cycle() -> str:
            pl = client.create_playlist(
                "Sumo Phase 1 Verify (safe to delete)",
                description="Temporary verification playlist created by scripts/spotify_cli.py",
                public=False,
            )
            client.add_to_playlist(pl.id, [uri])
            items = client.get_playlist_items(pl.id, limit=5)
            client.remove_from_playlist(pl.id, [uri])
            return f"created={pl.id}, items_after_add={len(items)}, removed=ok"

        results.append(_run_check("like_unlike_track", _like_cycle))
        results.append(_run_check("playlist_create_add_remove", _playlist_cycle))
    else:
        for cap in ("like_unlike_track", "playlist_create_add_remove"):
            results.append(
                CheckResult(cap, "SKIP", "Pass --include-writes to test library/playlist writes")
            )

    _print_table(results)
    return 1 if any(r.status == "FAIL" for r in results) else 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Sumo Phase 1 Spotify capability CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    login_p = sub.add_parser("login", help="Run PKCE login via local loopback callback")
    login_p.add_argument("--no-browser", action="store_true", help="Print URL instead of opening")

    sub.add_parser("logout", help="Delete stored Spotify tokens from OS keyring")
    sub.add_parser("status", help="Show redacted token status")
    sub.add_parser("devices", help="List Spotify Connect devices")
    sub.add_parser("state", help="Show current playback state")

    search_p = sub.add_parser("search", help="Search Spotify catalog")
    search_p.add_argument("query")
    search_p.add_argument("--type", dest="types", default="track", help="Comma-separated types")
    search_p.add_argument("--limit", type=int, default=10)

    play_p = sub.add_parser("play", help="Play track URI(s) or context URI")
    play_p.add_argument("--uri", action="append", help="Track URI (repeatable)")
    play_p.add_argument("--context-uri", help="Album/artist/playlist URI")
    play_p.add_argument("--device-id", help="Optional target device ID")

    sub.add_parser("pause", help="Pause playback")
    sub.add_parser("resume", help="Resume playback")
    sub.add_parser("next", help="Skip to next track")
    sub.add_parser("previous", help="Skip to previous track")

    vol_p = sub.add_parser("volume", help="Set playback volume (0-100)")
    vol_p.add_argument("percent", type=int)

    shuf_p = sub.add_parser("shuffle", help="Enable or disable shuffle")
    shuf_p.add_argument("state", choices=["on", "off"])

    q_p = sub.add_parser("queue", help="Add track URI/ID to queue")
    q_p.add_argument("uri")

    like_p = sub.add_parser("like", help="Like (save) a track URI/ID")
    like_p.add_argument("uri")

    unlike_p = sub.add_parser("unlike", help="Unlike (remove) a track URI/ID")
    unlike_p.add_argument("uri")

    is_liked_p = sub.add_parser("is-liked", help="Check if a track URI/ID is saved")
    is_liked_p.add_argument("uri")

    sub.add_parser("playlists", help="List current user playlists")

    read_pl_p = sub.add_parser("playlist-read", help="Read tracks from a playlist")
    read_pl_p.add_argument("playlist_id")

    create_pl_p = sub.add_parser("playlist-create", help="Create a playlist")
    create_pl_p.add_argument("name")
    create_pl_p.add_argument("--description", default="")
    create_pl_p.add_argument("--public", action="store_true")

    add_pl_p = sub.add_parser("playlist-add", help="Add track URI(s) to a playlist")
    add_pl_p.add_argument("playlist_id")
    add_pl_p.add_argument("uris", nargs="+")

    rem_pl_p = sub.add_parser("playlist-remove", help="Remove track URI(s) from a playlist")
    rem_pl_p.add_argument("playlist_id")
    rem_pl_p.add_argument("uris", nargs="+")

    top_p = sub.add_parser("top", help="Get top tracks or artists")
    top_p.add_argument("kind", choices=["tracks", "artists"])
    top_p.add_argument(
        "--range",
        dest="time_range",
        choices=["short_term", "medium_term", "long_term"],
        default="medium_term",
    )
    top_p.add_argument("--limit", type=int, default=10)

    recent_p = sub.add_parser("recent", help="Get recently played tracks")
    recent_p.add_argument("--limit", type=int, default=10)

    all_p = sub.add_parser("all", help="Exercise capabilities and print a pass/fail table")
    all_p.add_argument("--query", default="Daft Punk", help="Query used for search check")
    all_p.add_argument(
        "--include-playback",
        action="store_true",
        help="Also exercise live playback controls on your active device",
    )
    all_p.add_argument(
        "--include-writes",
        action="store_true",
        help="Also exercise like/unlike and temporary playlist create/add/remove",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        auth, client = _build_services()
    except ConfigError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    try:
        cmd: str = args.command
        if cmd == "login":
            token = auth.login(
                open_browser=not args.no_browser,
                url_printer=lambda url: print(f"Open this URL to authorize Spotify:\n{url}"),
            )
            print(f"Login successful! {token.redacted_summary()}")
            return 0
        if cmd == "logout":
            auth.logout()
            print("Stored Spotify tokens removed from OS keyring.")
            return 0
        if cmd == "status":
            stored = auth.load_token()
            print(stored.redacted_summary() if stored else "Not logged in.")
            return 0
        if cmd == "devices":
            for d in client.get_devices():
                flag = "active" if d.is_active else "idle"
                print(f"- {d.name} ({d.type}) [{flag}] id={d.id} vol={d.volume_percent}")
            return 0
        if cmd == "state":
            state = client.get_playback_state()
            print(state.model_dump_json(indent=2) if state else "No active playback (204).")
            return 0
        if cmd == "search":
            types = tuple(t.strip() for t in str(args.types).split(",") if t.strip())
            res = client.search(args.query, types=types, limit=args.limit)  # type: ignore[arg-type]
            for t in res.tracks:
                artists = ", ".join(a.name for a in t.artists)
                print(f"[track] {t.name} — {artists} ({t.uri})")
            for a in res.artists:
                print(f"[artist] {a.name} ({a.uri})")
            for al in res.albums:
                print(f"[album] {al.name} ({al.uri})")
            for p in res.playlists:
                print(f"[playlist] {p.name} ({p.uri})")
            return 0
        if cmd == "play":
            client.play(uris=args.uri, context_uri=args.context_uri, device_id=args.device_id)
            print("Playback started.")
            return 0
        if cmd == "pause":
            client.pause()
            print("Playback paused.")
            return 0
        if cmd == "resume":
            client.resume()
            print("Playback resumed.")
            return 0
        if cmd == "next":
            client.next_track()
            print("Skipped to next track.")
            return 0
        if cmd == "previous":
            client.previous_track()
            print("Skipped to previous track.")
            return 0
        if cmd == "volume":
            applied = client.set_volume(args.percent)
            print(f"Volume set to {applied}%.")
            return 0
        if cmd == "shuffle":
            applied_s = client.set_shuffle(args.state == "on")
            print(f"Shuffle set to {applied_s}.")
            return 0
        if cmd == "queue":
            uri = client.queue_add(args.uri)
            print(f"Queued {uri}.")
            return 0
        if cmd == "like":
            print(f"Liked {client.like_track(args.uri)}.")
            return 0
        if cmd == "unlike":
            print(f"Unliked {client.unlike_track(args.uri)}.")
            return 0
        if cmd == "is-liked":
            print(f"Liked: {client.is_track_liked(args.uri)}")
            return 0
        if cmd == "playlists":
            for p in client.list_playlists():
                print(f"- {p.name} (id={p.id}, items={p.total_items}, owner={p.owner_name})")
            return 0
        if cmd == "playlist-read":
            for t in client.get_playlist_items(args.playlist_id):
                artists = ", ".join(a.name for a in t.artists)
                print(f"- {t.name} — {artists} ({t.uri})")
            return 0
        if cmd == "playlist-create":
            pl = client.create_playlist(
                args.name,
                description=args.description,
                public=args.public,
            )
            print(f"Created playlist '{pl.name}' id={pl.id} url={pl.external_url}")
            return 0
        if cmd == "playlist-add":
            snap = client.add_to_playlist(args.playlist_id, args.uris)
            print(f"Added {len(args.uris)} item(s). snapshot_id={snap}")
            return 0
        if cmd == "playlist-remove":
            snap = client.remove_from_playlist(args.playlist_id, args.uris)
            print(f"Removed {len(args.uris)} item(s). snapshot_id={snap}")
            return 0
        if cmd == "top":
            time_range: TimeRange = args.time_range
            if args.kind == "tracks":
                for t in client.get_top_tracks(time_range=time_range, limit=args.limit):
                    print(f"- {t.name} ({t.uri})")
            else:
                for a in client.get_top_artists(time_range=time_range, limit=args.limit):
                    print(f"- {a.name} ({a.uri})")
            return 0
        if cmd == "recent":
            for item in client.get_recently_played(limit=args.limit):
                print(f"- {item.played_at}: {item.track.name} ({item.track.uri})")
            return 0
        if cmd == "all":
            return _run_all(
                client,
                query=args.query,
                include_playback=args.include_playback,
                include_writes=args.include_writes,
            )
        return 2
    except SpotifyError as exc:
        print(f"ERROR [{exc.code}]: {exc.message}", file=sys.stderr)
        return 1
    finally:
        client.close()
        auth.close()


if __name__ == "__main__":
    raise SystemExit(main())
