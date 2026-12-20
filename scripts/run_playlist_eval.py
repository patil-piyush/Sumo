"""Phase 3 playlist quality evaluation runner (mocked CI or opt-in live Spotify)."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.agent import PlaylistPipeline  # noqa: E402
from src.config import load_config  # noqa: E402
from src.memory import MemoryService, TasteSummary, open_database  # noqa: E402
from src.providers import ChatResponse, FakeProvider, LLMProvider, OllamaProvider  # noqa: E402
from src.spotify import (  # noqa: E402
    Artist,
    Playlist,
    SearchResult,
    SpotifyAuth,
    SpotifyClient,
    SpotifyHttpClient,
    Track,
)

DEFAULT_PLAYLIST_CASES = ROOT / "tests" / "golden_commands" / "playlist_cases.json"
LIVE_PLAYLIST_PREFIX = "Sumo Eval:"


def _fake_candidates_json(count: int, *, familiar_prefix: str = "Familiar") -> str:
    items = []
    for i in range(1, count + 1):
        if i <= 6:
            items.append({"title": f"{familiar_prefix} Song {i}", "artist": f"Artist {i}"})
        else:
            items.append({"title": f"Discovery Song {i}", "artist": f"New Artist {i}"})
    return json.dumps(items)


def _build_mock_spotify() -> MagicMock:
    sp = MagicMock()
    created_counter = {"n": 0}

    def _search(query: str, **_kw: Any) -> SearchResult:
        q = query.strip()
        slug = q.lower().replace(" ", "_")[:24]
        if "missing" in slug:
            return SearchResult(tracks=(), tracks_total=0)
        if q.lower().startswith("familiar song"):
            num = q.split()[2] if len(q.split()) >= 3 else "1"
            uri = f"spotify:track:fam_{num}"
            title = f"Familiar Song {num}"
            artist = f"Artist {num}"
        else:
            uri = f"spotify:track:{slug}"
            title = " ".join(q.split()[0:3])
            artist = "Various Artists"
        return SearchResult(
            tracks=(
                Track(
                    id=uri.split(":")[-1],
                    uri=uri,
                    name=str(title),
                    artists=(Artist(id="a1", uri="spotify:artist:a1", name=artist),),
                ),
            ),
            tracks_total=1,
        )

    def _create_playlist(name: str, **_kw: Any) -> Playlist:
        created_counter["n"] += 1
        pid = f"eval_pl_{created_counter['n']}"
        return Playlist(
            id=pid,
            uri=f"spotify:playlist:{pid}",
            name=name,
            external_url=f"https://open.spotify.com/playlist/{pid}",
        )

    sp.search.side_effect = _search
    sp.create_playlist.side_effect = _create_playlist
    sp.add_to_playlist.return_value = "snap_eval"
    return sp


def run_playlist_eval(
    cases: list[dict[str, Any]],
    *,
    mode: str,
    provider_kind: str,
    model: str,
    host: str = "http://127.0.0.1:11434",
    num_ctx: int = 4096,
    dry_run: bool = False,
) -> dict[str, Any]:
    conn = open_database(":memory:", load_vec=False)
    memory = MemoryService(conn)
    memory.save_taste_snapshot(
        TasteSummary(
            top_artists=("Arijit Singh", "Daft Punk", "Ajay-Atul"),
            familiar_track_uris=tuple(f"spotify:track:fam_{i}" for i in range(1, 7)),
            sources_used=("playlists", "top_tracks"),
            confidence="medium",
            summary_text="Frequent artists: Arijit Singh, Daft Punk, Ajay-Atul",
        )
    )

    live_auth: SpotifyAuth | None = None
    live_spotify: SpotifyClient | None = None
    if mode == "live":
        cfg = load_config(ROOT / ".env")
        live_auth = SpotifyAuth(
            client_id=cfg.spotify_client_id,
            redirect_uri=cfg.spotify_redirect_uri,
        )
        live_spotify = SpotifyClient(SpotifyHttpClient(live_auth))

    rows: list[dict[str, Any]] = []
    valid_ratios: list[float] = []
    total_duplicates = 0
    size_matches = 0
    creation_cases = 0

    try:
        for case in cases:
            sp: Any = (
                live_spotify
                if mode == "live" and live_spotify is not None
                else _build_mock_spotify()
            )
            provider: LLMProvider
            owned_ollama: OllamaProvider | None = None
            if provider_kind == "fake":
                size = case["size"] or 10
                provider = FakeProvider(
                    responses=[ChatResponse(content=_fake_candidates_json(size + 6))]
                )
            else:
                owned_ollama = OllamaProvider(model=model, host=host, num_ctx=num_ctx, think=False)
                provider = owned_ollama

            try:
                pipeline = PlaylistPipeline(spotify=sp, provider=provider, memory=memory)
                name = f"{LIVE_PLAYLIST_PREFIX} {case['id']}" if mode == "live" else case["id"]
                res = pipeline.generate(
                    case["prompt"],
                    size=case["size"],
                    explicit_request=case["explicit_request"],
                    new_songs_enabled=case["new_songs_enabled"],
                    name=name,
                    public=False,
                    dry_run=dry_run,
                )
            finally:
                if owned_ollama is not None:
                    owned_ollama.close()

            expected = case["expected_status"]
            if dry_run and expected == "created":
                expected = "preview"
            status_ok = res.status == expected

            valid_rate = 0.0
            if case["expected_status"] == "created" and case["size"]:
                creation_cases += 1
                valid_rate = round((res.tracks_added / case["size"]) * 100.0, 2)
                valid_ratios.append(valid_rate)
                total_duplicates += res.duplicates_removed
                if res.tracks_added == case["size"]:
                    size_matches += 1

            rows.append(
                {
                    "id": case["id"],
                    "category": case["category"],
                    "status": res.status,
                    "expected_status": expected,
                    "passed": status_ok,
                    "size_requested": case["size"],
                    "tracks_added": res.tracks_added,
                    "valid_track_rate": valid_rate
                    if case["expected_status"] == "created"
                    else None,
                    "unresolved_count": res.unresolved_count,
                    "duplicates_removed": res.duplicates_removed,
                    "playlist_id": res.playlist_id,
                    "latency_ms": round(res.latency_ms, 1),
                    "sample_tracks": list(res.sample_tracks[:3]),
                }
            )
    finally:
        if live_spotify is not None:
            live_spotify.close()
        if live_auth is not None:
            live_auth.close()
        conn.close()

    avg_valid = round(sum(valid_ratios) / len(valid_ratios), 2) if valid_ratios else 0.0
    passed_count = sum(1 for r in rows if r["passed"])
    return {
        "date": datetime.now(UTC).isoformat(),
        "mode": mode,
        "dry_run": dry_run,
        "provider": provider_kind,
        "model": model,
        "total": len(rows),
        "passed": passed_count,
        "failed": len(rows) - passed_count,
        "avg_valid_track_rate": avg_valid,
        "size_accuracy": (
            round((size_matches / creation_cases) * 100.0, 2) if creation_cases else 0.0
        ),
        "total_duplicates_removed": total_duplicates,
        "cases": rows,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Sumo Phase 3 playlist quality evaluation")
    parser.add_argument("--cases", type=Path, default=DEFAULT_PLAYLIST_CASES)
    parser.add_argument("--mode", choices=["mock", "live"], default="mock")
    parser.add_argument("--provider", choices=["fake", "ollama"], default="fake")
    parser.add_argument("--model", default="fake-tool-model")
    parser.add_argument("--host", default="http://127.0.0.1:11434")
    parser.add_argument("--num-ctx", type=int, default=4096)
    parser.add_argument("--dry-run", action="store_true", help="Do not create playlists on Spotify")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)

    payload = json.loads(args.cases.read_text(encoding="utf-8"))
    report = run_playlist_eval(
        payload["cases"],
        mode=args.mode,
        provider_kind=args.provider,
        model=args.model,
        host=args.host,
        num_ctx=args.num_ctx,
        dry_run=args.dry_run,
    )
    print(
        f"Playlist Eval [{report['mode']}] provider={report['provider']} model={report['model']} "
        f"| {report['passed']}/{report['total']} passed "
        f"| avg_valid_track_rate={report['avg_valid_track_rate']}% "
        f"| size_accuracy={report['size_accuracy']}%"
    )
    for row in report["cases"]:
        mark = "PASS" if row["passed"] else "FAIL"
        print(
            f"  [{mark}] {row['id']:<28} {row['status']:<14} "
            f"{row['tracks_added']}/{row['size_requested']} ({row['latency_ms']:.0f}ms)"
        )
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(f"\nSaved report to {args.out}")
    return 0 if report["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
