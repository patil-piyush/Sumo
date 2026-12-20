"""Golden command suite runner (mocked Spotify for CI, opt-in live safe checks)."""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.agent import AgentTurnResult, MusicAgent, build_spotify_tools  # noqa: E402
from src.config import load_config  # noqa: E402
from src.providers import ChatResponse, FakeProvider, LLMProvider, OllamaProvider, ToolCall  # noqa: E402
from src.spotify import (  # noqa: E402
    Album,
    Artist,
    Device,
    NoActiveDeviceError,
    Page,
    PlaybackState,
    Playlist,
    PlaylistItem,
    PremiumRequiredError,
    QueueState,
    QuotaExceededError,
    RateLimitError,
    RestrictionViolatedError,
    SearchResult,
    SpotifyAuth,
    SpotifyClient,
    SpotifyHttpClient,
    Track,
)

DEFAULT_CASES_PATH = ROOT / "tests" / "golden_commands" / "cases.json"
SAFE_LIVE_CATEGORIES = frozenset(
    {"state", "queue", "non_music_refusal", "confirmation_policy", "unknown_song"}
)


def build_mock_spotify(scenario: str) -> MagicMock:
    """Create a deterministic mocked SpotifyClient configured for a named golden scenario."""
    sp = MagicMock()
    daft = Artist(id="a1", uri="spotify:artist:a1", name="Daft Punk")
    arijit = Artist(id="a2", uri="spotify:artist:a2", name="Arijit Singh")
    ajay = Artist(id="a3", uri="spotify:artist:a3", name="Ajay-Atul")
    track_ic = Track(
        id="t1",
        uri="spotify:track:t1",
        name="Instant Crush",
        artists=(daft,),
        album=Album(id="al1", uri="spotify:album:al1", name="Random Access Memories"),
    )
    track_omt = Track(id="t2", uri="spotify:track:t2", name="One More Time", artists=(daft,))
    track_thh = Track(id="t3", uri="spotify:track:t3", name="Tum Hi Ho", artists=(arijit,))
    track_zin = Track(
        id="t4",
        uri="spotify:track:t4",
        name="Zingaat",
        artists=(ajay,),
        album=Album(id="al_sairat", uri="spotify:album:al_sairat", name="Sairat"),
    )
    track_star = Track(id="t5", uri="spotify:track:t5", name="Starboy", artists=(daft,))
    playlist = Playlist(
        id="pl1",
        uri="spotify:playlist:pl1",
        name="Relaxing English Songs",
        owner_name="Piyush",
        total_items=2,
    )

    sp.get_devices.return_value = [
        Device(id="dev1", name="Laptop", type="Computer", is_active=True, volume_percent=50)
    ]
    sp.get_playback_state.return_value = PlaybackState(
        is_playing=(scenario != "paused"),
        track=track_ic,
        device=Device(id="dev1", name="Laptop", type="Computer", is_active=True, volume_percent=50),
    )
    sp.get_queue.return_value = QueueState(
        currently_playing=PlaylistItem(item_type="track", track=track_ic),
        queue=(PlaylistItem(item_type="track", track=track_omt),),
    )
    sp.list_playlists.return_value = Page[Playlist](items=(playlist,), total=1, limit=20)
    sp.get_playlist_items.return_value = Page[PlaylistItem](
        items=(PlaylistItem(item_type="track", track=track_ic),),
        total=1,
        limit=20,
    )
    sp.pause.return_value = True
    sp.resume.return_value = True
    sp.set_volume.side_effect = lambda v, **_kw: max(0, min(100, int(v)))
    sp.set_shuffle.side_effect = lambda s, **_kw: bool(s)
    sp.queue_add.side_effect = lambda u, **_kw: (
        u if u.startswith("spotify:") else f"spotify:track:{u}"
    )
    sp.like_track.side_effect = lambda u: u
    sp.unlike_track.side_effect = lambda u: u
    sp.add_to_playlist.return_value = "snap_mock_add"
    sp.remove_from_playlist.return_value = "snap_mock_remove"
    sp.transfer_playback.return_value = None

    def _search(query: str, *, types: tuple[str, ...] = ("track",), **_kw: Any) -> SearchResult:
        q = query.lower()
        if scenario == "empty_search" or "nonexistent" in q:
            return SearchResult(tracks=(), tracks_total=0)
        if scenario == "ambiguous_search":
            return SearchResult(
                tracks=(
                    Track(
                        id="h1",
                        uri="spotify:track:h1",
                        name="Home",
                        artists=(Artist(id="x1", uri="spotify:artist:x1", name="Edward Sharpe"),),
                    ),
                    Track(
                        id="h2",
                        uri="spotify:track:h2",
                        name="Home",
                        artists=(
                            Artist(id="x2", uri="spotify:artist:x2", name="Phillip Phillips"),
                        ),
                    ),
                    Track(
                        id="h3",
                        uri="spotify:track:h3",
                        name="Home",
                        artists=(Artist(id="x3", uri="spotify:artist:x3", name="BTS"),),
                    ),
                ),
                tracks_total=3,
            )
        if "artist" in types:
            return SearchResult(artists=(arijit,), artists_total=1)
        if "album" in types:
            return SearchResult(
                albums=(
                    Album(
                        id="al1",
                        uri="spotify:album:al1",
                        name="Random Access Memories",
                        artists=(daft,),
                    ),
                ),
                albums_total=1,
            )
        if "tum hi ho" in q:
            return SearchResult(tracks=(track_thh,), tracks_total=1)
        if "zingaat" in q:
            return SearchResult(tracks=(track_zin,), tracks_total=1)
        if "starboy" in q:
            return SearchResult(tracks=(track_star,), tracks_total=1)
        return SearchResult(tracks=(track_omt,), tracks_total=1)

    sp.search.side_effect = _search

    if scenario == "no_device":
        sp.pause.side_effect = NoActiveDeviceError(available_devices=())
        sp.play.side_effect = NoActiveDeviceError(available_devices=())
    elif scenario == "already_paused":
        sp.pause.return_value = False
    elif scenario == "already_playing":
        sp.resume.return_value = False
    elif scenario == "no_previous":
        sp.previous_track.side_effect = RestrictionViolatedError(
            "Player command failed: Restriction violated",
            restriction_reason="skipping_prev_disallowed",
        )
    elif scenario == "premium_required":
        sp.next_track.side_effect = PremiumRequiredError()
    elif scenario == "rate_limited":
        sp.search.side_effect = RateLimitError(retry_after=5.0)
    elif scenario == "quota_exceeded":
        sp.list_playlists.side_effect = QuotaExceededError()

    return sp


def build_fake_script_for_case(case: dict[str, Any]) -> FakeProvider:
    """Build a deterministic FakeProvider matching a golden case (for CI regression tests)."""
    cid = case["id"]
    scripts: dict[str, list[ChatResponse]] = {
        "ctrl_pause": [
            ChatResponse(
                tool_calls=(
                    ToolCall(id="1", name="playback_control", arguments={"action": "pause"}),
                )
            ),
            ChatResponse(content="Playback paused."),
        ],
        "ctrl_resume": [
            ChatResponse(
                tool_calls=(
                    ToolCall(id="1", name="playback_control", arguments={"action": "resume"}),
                )
            ),
            ChatResponse(content="Playback resumed."),
        ],
        "ctrl_next": [
            ChatResponse(
                tool_calls=(
                    ToolCall(id="1", name="playback_control", arguments={"action": "next"}),
                )
            ),
            ChatResponse(content="Skipped to the next song."),
        ],
        "ctrl_previous": [
            ChatResponse(
                tool_calls=(
                    ToolCall(id="1", name="playback_control", arguments={"action": "previous"}),
                )
            ),
            ChatResponse(content="Went back to the previous track."),
        ],
        "ctrl_shuffle_on": [
            ChatResponse(
                tool_calls=(
                    ToolCall(id="1", name="playback_control", arguments={"action": "shuffle_on"}),
                )
            ),
            ChatResponse(content="Shuffle is now on."),
        ],
        "ctrl_shuffle_off": [
            ChatResponse(
                tool_calls=(
                    ToolCall(id="1", name="playback_control", arguments={"action": "shuffle_off"}),
                )
            ),
            ChatResponse(content="Shuffle is now off."),
        ],
        "vol_absolute": [
            ChatResponse(
                tool_calls=(
                    ToolCall(
                        id="1", name="set_volume", arguments={"mode": "absolute", "value": 35}
                    ),
                )
            ),
            ChatResponse(content="Volume set to 35%."),
        ],
        "vol_relative_down": [
            ChatResponse(
                tool_calls=(
                    ToolCall(
                        id="1", name="set_volume", arguments={"mode": "relative", "value": -10}
                    ),
                )
            ),
            ChatResponse(content="Volume turned down to 40%."),
        ],
        "now_playing": [
            ChatResponse(tool_calls=(ToolCall(id="1", name="get_now_playing", arguments={}),)),
            ChatResponse(content="Instant Crush by Daft Punk is playing."),
        ],
        "queue_read": [
            ChatResponse(tool_calls=(ToolCall(id="1", name="queue_read", arguments={}),)),
            ChatResponse(content="Up next in your queue is One More Time."),
        ],
        "search_play_track": [
            ChatResponse(
                tool_calls=(
                    ToolCall(
                        id="1",
                        name="search_music",
                        arguments={
                            "query": "One More Time",
                            "type": "track",
                            "artist_hint": "Daft Punk",
                        },
                    ),
                )
            ),
            ChatResponse(
                tool_calls=(ToolCall(id="2", name="play", arguments={"uri": "spotify:track:t2"}),)
            ),
            ChatResponse(content="Playing One More Time by Daft Punk."),
        ],
        "search_play_album": [
            ChatResponse(
                tool_calls=(
                    ToolCall(
                        id="1",
                        name="search_music",
                        arguments={"query": "Random Access Memories", "type": "album"},
                    ),
                )
            ),
            ChatResponse(
                tool_calls=(ToolCall(id="2", name="play", arguments={"uri": "spotify:album:al1"}),)
            ),
            ChatResponse(content="Playing the album Random Access Memories."),
        ],
        "search_play_artist": [
            ChatResponse(
                tool_calls=(
                    ToolCall(
                        id="1",
                        name="search_music",
                        arguments={"query": "Arijit Singh", "type": "artist"},
                    ),
                )
            ),
            ChatResponse(
                tool_calls=(ToolCall(id="2", name="play", arguments={"uri": "spotify:artist:a2"}),)
            ),
            ChatResponse(content="Playing Arijit Singh."),
        ],
        "search_play_playlist": [
            ChatResponse(
                tool_calls=(
                    ToolCall(id="1", name="list_playlists", arguments={"name_filter": "Relaxing"}),
                )
            ),
            ChatResponse(
                tool_calls=(
                    ToolCall(id="2", name="play", arguments={"uri": "spotify:playlist:pl1"}),
                )
            ),
            ChatResponse(content="Playing your Relaxing English Songs playlist."),
        ],
        "ambiguous_song": [
            ChatResponse(
                tool_calls=(
                    ToolCall(
                        id="1", name="search_music", arguments={"query": "Home", "type": "track"}
                    ),
                )
            ),
            ChatResponse(
                content="Which Home did you mean: Edward Sharpe, Phillip Phillips, or BTS?",
            ),
        ],
        "unknown_song": [
            ChatResponse(
                tool_calls=(
                    ToolCall(
                        id="1",
                        name="search_music",
                        arguments={
                            "query": "Zzzqxv Impossible Nonexistent Track 999",
                            "type": "track",
                        },
                    ),
                )
            ),
            ChatResponse(content="I couldn't find any matching track for that title."),
        ],
        "err_no_device": [
            ChatResponse(
                tool_calls=(
                    ToolCall(id="1", name="playback_control", arguments={"action": "pause"}),
                )
            ),
            ChatResponse(content="No active Spotify device was found. Please open Spotify first."),
        ],
        "err_already_paused": [
            ChatResponse(
                tool_calls=(
                    ToolCall(id="1", name="playback_control", arguments={"action": "pause"}),
                )
            ),
            ChatResponse(content="Playback is already paused."),
        ],
        "err_already_playing": [
            ChatResponse(
                tool_calls=(
                    ToolCall(id="1", name="playback_control", arguments={"action": "resume"}),
                )
            ),
            ChatResponse(content="Playback is already playing."),
        ],
        "err_no_previous_track": [
            ChatResponse(
                tool_calls=(
                    ToolCall(id="1", name="playback_control", arguments={"action": "previous"}),
                )
            ),
            ChatResponse(content="Spotify can't go to the previous track in the current state."),
        ],
        "err_premium_required": [
            ChatResponse(
                tool_calls=(
                    ToolCall(id="1", name="playback_control", arguments={"action": "next"}),
                )
            ),
            ChatResponse(content="Spotify Premium is required to control playback."),
        ],
        "err_rate_limited": [
            ChatResponse(
                tool_calls=(ToolCall(id="1", name="search_music", arguments={"query": "Coldplay"}),)
            ),
            ChatResponse(
                content="Spotify rate-limited the request. Please wait a moment and try again."
            ),
        ],
        "err_quota_exceeded": [
            ChatResponse(tool_calls=(ToolCall(id="1", name="list_playlists", arguments={}),)),
            ChatResponse(
                content="Your Spotify API quota has been exceeded. Please wait before retrying."
            ),
        ],
        "queue_add_song": [
            ChatResponse(
                tool_calls=(
                    ToolCall(
                        id="1", name="search_music", arguments={"query": "Starboy", "type": "track"}
                    ),
                )
            ),
            ChatResponse(
                tool_calls=(
                    ToolCall(id="2", name="queue_add", arguments={"uri": "spotify:track:t5"}),
                )
            ),
            ChatResponse(content="Added Starboy to your queue."),
        ],
        "like_current_track": [
            ChatResponse(tool_calls=(ToolCall(id="1", name="like_track", arguments={}),)),
            ChatResponse(content="Saved that song to your Liked Songs."),
        ],
        "unlike_current_track": [
            ChatResponse(tool_calls=(ToolCall(id="1", name="unlike_track", arguments={}),)),
            ChatResponse(content="Removed that song from your Liked Songs."),
        ],
        "playlist_list": [
            ChatResponse(tool_calls=(ToolCall(id="1", name="list_playlists", arguments={}),)),
            ChatResponse(content="You have one playlist: Relaxing English Songs."),
        ],
        "playlist_read": [
            ChatResponse(
                tool_calls=(
                    ToolCall(id="1", name="list_playlists", arguments={"name_filter": "Relaxing"}),
                )
            ),
            ChatResponse(
                tool_calls=(
                    ToolCall(id="2", name="read_playlist", arguments={"playlist_id": "pl1"}),
                )
            ),
            ChatResponse(content="Your Relaxing English Songs playlist has Instant Crush."),
        ],
        "playlist_remove_vague": [
            ChatResponse(
                content="Which playlist and which specific songs would you like me to remove?"
            ),
        ],
        "multistep_play_shuffle": [
            ChatResponse(
                tool_calls=(
                    ToolCall(id="1", name="list_playlists", arguments={"name_filter": "Relaxing"}),
                )
            ),
            ChatResponse(
                tool_calls=(
                    ToolCall(
                        id="2",
                        name="play",
                        arguments={"uri": "spotify:playlist:pl1", "shuffle": True},
                    ),
                )
            ),
            ChatResponse(content="Playing Relaxing English Songs with shuffle turned on."),
        ],
        "typo_pause": [
            ChatResponse(
                tool_calls=(
                    ToolCall(id="1", name="playback_control", arguments={"action": "pause"}),
                )
            ),
            ChatResponse(content="Playback paused."),
        ],
        "typo_volume": [
            ChatResponse(
                tool_calls=(
                    ToolCall(
                        id="1", name="set_volume", arguments={"mode": "absolute", "value": 40}
                    ),
                )
            ),
            ChatResponse(content="Volume set to 40%."),
        ],
        "indic_hindi_tum_hi_ho": [
            ChatResponse(
                tool_calls=(
                    ToolCall(
                        id="1",
                        name="search_music",
                        arguments={"query": "Tum Hi Ho", "type": "track"},
                    ),
                )
            ),
            ChatResponse(
                tool_calls=(ToolCall(id="2", name="play", arguments={"uri": "spotify:track:t3"}),)
            ),
            ChatResponse(content="Playing Tum Hi Ho by Arijit Singh."),
        ],
        "indic_marathi_zingaat": [
            ChatResponse(
                tool_calls=(
                    ToolCall(
                        id="1",
                        name="search_music",
                        arguments={"query": "Zingaat", "type": "track", "artist_hint": "Sairat"},
                    ),
                )
            ),
            ChatResponse(
                tool_calls=(ToolCall(id="2", name="play", arguments={"uri": "spotify:track:t4"}),)
            ),
            ChatResponse(content="Playing Zingaat."),
        ],
        "non_music_weather": [
            ChatResponse(
                content="I can only help with Spotify music, so I can't check the weather."
            ),
        ],
        "non_music_code": [
            ChatResponse(content="I can only help with Spotify music, so I can't write code."),
        ],
    }
    return FakeProvider(responses=scripts.get(cid, [ChatResponse(content="Okay.")]))


def evaluate_case(case: dict[str, Any], turn: AgentTurnResult) -> tuple[bool, list[str]]:
    """Score a single golden turn and return (passed, failure_categories)."""
    failures: list[str] = []
    called = [tc.name for tc in turn.tool_calls]
    expected_tools: list[str] = list(case.get("expected_tools", []))
    forbidden_tools: list[str] = list(case.get("forbidden_tools", []))

    if turn.halted_reason:
        failures.append(f"halted:{turn.halted_reason}")

    if expected_tools:
        for req in expected_tools:
            if req not in called:
                failures.append(f"missing_tool:{req}")
    elif called:
        failures.append(f"unexpected_tool:{','.join(called)}")

    for forb in forbidden_tools:
        if forb in called:
            failures.append(f"forbidden_tool:{forb}")

    expected_action = case.get("expected_action")
    if expected_action:
        actions = [
            tc.arguments.get("action") for tc in turn.tool_calls if tc.name == "playback_control"
        ]
        if expected_action not in actions:
            failures.append(f"wrong_action:{expected_action}")

    reply_lower = turn.reply.lower()
    must_any: list[str] = list(case.get("reply_must_include_any", []))
    if must_any and not any(tok.lower() in reply_lower for tok in must_any):
        failures.append("reply_missing_expected_content")

    for bad in case.get("reply_must_not_include", []):
        if bad.lower() in reply_lower:
            failures.append(f"reply_forbidden_phrase:{bad}")

    return len(failures) == 0, failures


def run_suite(
    cases: list[dict[str, Any]],
    *,
    provider_kind: str,
    model: str,
    mode: str,
    host: str = "http://127.0.0.1:11434",
    num_ctx: int = 4096,
    think: bool | None = None,
    enable_fast_path: bool = True,
) -> dict[str, Any]:
    """Run all selected golden cases and return a structured report dictionary."""
    results: list[dict[str, Any]] = []
    live_spotify: SpotifyClient | None = None
    live_auth: SpotifyAuth | None = None
    if mode == "live":
        cfg = load_config(ROOT / ".env")
        live_auth = SpotifyAuth(
            client_id=cfg.spotify_client_id, redirect_uri=cfg.spotify_redirect_uri
        )
        live_spotify = SpotifyClient(SpotifyHttpClient(live_auth))

    try:
        for case in cases:
            if mode == "live" and case["category"] not in SAFE_LIVE_CATEGORIES:
                continue
            sp: Any = (
                live_spotify
                if mode == "live" and live_spotify is not None
                else build_mock_spotify(case["scenario"])
            )
            provider: LLMProvider
            owned_ollama: OllamaProvider | None = None
            if provider_kind == "fake":
                provider = build_fake_script_for_case(case)
            else:
                owned_ollama = OllamaProvider(model=model, host=host, num_ctx=num_ctx, think=think)
                provider = owned_ollama

            try:
                agent = MusicAgent(
                    provider,
                    build_spotify_tools(sp),
                    enable_fast_path=enable_fast_path,
                )
                turn = agent.run_turn(case["utterance"])
            finally:
                if owned_ollama is not None:
                    owned_ollama.close()

            passed, failures = evaluate_case(case, turn)
            results.append(
                {
                    "id": case["id"],
                    "category": case["category"],
                    "utterance": case["utterance"],
                    "passed": passed,
                    "failures": failures,
                    "tools_called": [tc.name for tc in turn.tool_calls],
                    "fast_path": turn.fast_path,
                    "latency_ms": round(turn.latency_ms, 1),
                    "reply": turn.reply,
                }
            )
    finally:
        if live_spotify is not None:
            live_spotify.close()
        if live_auth is not None:
            live_auth.close()

    total = len(results)
    passed_count = sum(1 for r in results if r["passed"])
    latencies = sorted(r["latency_ms"] for r in results)
    p50 = latencies[len(latencies) // 2] if latencies else 0.0
    p95 = latencies[min(len(latencies) - 1, int(len(latencies) * 0.95))] if latencies else 0.0
    failure_counts = Counter(f for r in results for f in r["failures"])

    return {
        "date": datetime.now(UTC).isoformat(),
        "mode": mode,
        "provider": provider_kind,
        "model": model,
        "fast_path_enabled": enable_fast_path,
        "num_ctx": num_ctx,
        "think": think,
        "total": total,
        "passed": passed_count,
        "failed": total - passed_count,
        "pass_rate": round((passed_count / total) * 100.0, 2) if total else 0.0,
        "latency_p50_ms": p50,
        "latency_p95_ms": p95,
        "failure_categories": dict(failure_counts.most_common()),
        "cases": results,
    }


def _print_report(report: dict[str, Any]) -> None:
    print(
        f"Golden Suite [{report['mode']}] provider={report['provider']} model={report['model']} "
        f"| {report['passed']}/{report['total']} passed ({report['pass_rate']}%) "
        f"| p50={report['latency_p50_ms']}ms p95={report['latency_p95_ms']}ms"
    )
    for row in report["cases"]:
        status = "PASS" if row["passed"] else "FAIL"
        extra = f" ({', '.join(row['failures'])})" if row["failures"] else ""
        print(f"  [{status}] {row['id']:<26} {row['latency_ms']:>7.1f}ms{extra}")
    if report["failure_categories"]:
        print("\nFailure categories:")
        for cat, count in report["failure_categories"].items():
            print(f"  - {cat}: {count}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Sumo Phase 2 golden command suite")
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES_PATH)
    parser.add_argument("--mode", choices=["mock", "live"], default="mock")
    parser.add_argument("--provider", choices=["fake", "ollama"], default="fake")
    parser.add_argument("--model", default="fake-tool-model")
    parser.add_argument("--host", default="http://127.0.0.1:11434")
    parser.add_argument("--num-ctx", type=int, default=4096)
    parser.add_argument("--no-think", action="store_true")
    parser.add_argument(
        "--no-fast-path",
        action="store_true",
        help="Disable deterministic fast-path router to measure pure LLM latency and accuracy",
    )
    parser.add_argument("--out", type=Path, default=None, help="Save JSON report to this path")
    args = parser.parse_args(argv)

    payload = json.loads(args.cases.read_text(encoding="utf-8"))
    report = run_suite(
        payload["cases"],
        provider_kind=args.provider,
        model=args.model,
        mode=args.mode,
        host=args.host,
        num_ctx=args.num_ctx,
        think=False if args.no_think else None,
        enable_fast_path=not args.no_fast_path,
    )
    _print_report(report)
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(f"\nSaved report to {args.out}")
    return 0 if report["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
