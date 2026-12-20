"""Interactive text CLI REPL for the Phase 2 Sumo Music Agent."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.agent import MusicAgent, build_spotify_tools  # noqa: E402
from src.config import ConfigError, load_config  # noqa: E402
from src.providers import FakeProvider, Message, OllamaProvider  # noqa: E402
from src.spotify import SpotifyAuth, SpotifyClient, SpotifyHttpClient  # noqa: E402


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Sumo text-only agent CLI (Phase 2)")
    parser.add_argument("--provider", choices=["ollama", "fake"], default="ollama")
    parser.add_argument("--model", default="qwen3:4b", help="Ollama model tag")
    parser.add_argument("--num-ctx", type=int, default=4096)
    parser.add_argument("--debug", action="store_true", help="Print tool calls and latency")
    parser.add_argument(
        "--think",
        action="store_true",
        help="Enable thinking mode on hybrid models (slower; off by default for latency)",
    )
    parser.add_argument(
        "--no-fast-path",
        action="store_true",
        help="Disable deterministic fast-path bypass for simple playback commands",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        cfg = load_config(ROOT / ".env")
    except ConfigError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    auth = SpotifyAuth(client_id=cfg.spotify_client_id, redirect_uri=cfg.spotify_redirect_uri)
    spotify = SpotifyClient(SpotifyHttpClient(auth))

    provider: OllamaProvider | FakeProvider
    if args.provider == "ollama":
        provider = OllamaProvider(
            model=args.model,
            host=cfg.ollama_host,
            num_ctx=args.num_ctx,
            think=bool(args.think),
        )
        if not provider.health_check():
            print(
                f"ERROR: Ollama is not reachable at {cfg.ollama_host}. "
                "Start Ollama first ('ollama serve').",
                file=sys.stderr,
            )
            spotify.close()
            auth.close()
            return 1
    else:
        provider = FakeProvider()

    agent = MusicAgent(
        provider,
        build_spotify_tools(spotify),
        enable_fast_path=not args.no_fast_path,
    )
    history: list[Message] = []
    print(
        f"Sumo CLI ready (provider={provider.name}, model={provider.model}). Type 'exit' to quit."
    )

    try:
        while True:
            try:
                user_text = input("you> ").strip()
            except EOFError, KeyboardInterrupt:
                print()
                break
            if not user_text:
                continue
            if user_text.lower() in {"exit", "quit", ":q"}:
                break

            turn = agent.run_turn(user_text, history=history)
            if args.debug:
                print(
                    f"[debug] steps={turn.steps} latency={turn.latency_ms:.0f}ms "
                    f"fast_path={turn.fast_path} "
                    f"halted={turn.halted_reason} error={turn.error_code}"
                )
                for call in turn.tool_calls:
                    status = "OK" if call.result.ok else f"ERR:{call.result.error_code}"
                    print(
                        f"  tool {call.name}({call.arguments}) -> [{status}] {call.result.message}"
                    )
            print(f"sumo> {turn.reply}")
            history.append(Message(role="user", content=user_text))
            history.append(Message(role="assistant", content=turn.reply))
    finally:
        if isinstance(provider, OllamaProvider):
            provider.close()
        spotify.close()
        auth.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
