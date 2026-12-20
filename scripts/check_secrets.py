"""Pre-commit and repository secret scanner (stdlib only)."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

FORBIDDEN_FILENAMES = re.compile(
    r"(^|/)\.env(\.(?!example$).+)?$|(^|/).*token.*\.json$|\.(pem|key|p12|pfx)$",
    re.IGNORECASE,
)

# Patterns that should never appear in committed files.
SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "Spotify client secret assignment",
        re.compile(r"(?i)SPOTIFY_CLIENT_SECRET\s*=\s*['\"]?[A-Za-z0-9]{16,}"),
    ),
    (
        "Spotify Client ID hex literal in .env format",
        re.compile(r"(?i)SPOTIFY_CLIENT_ID\s*=\s*['\"]?[a-f0-9]{32}['\"]?"),
    ),
    ("Bearer token literal", re.compile(r"Bearer\s+[A-Za-z0-9\-._~+/]{40,}={0,2}")),
    (
        "Spotify refresh token assignment",
        re.compile(r"(?i)refresh_token['\"]?\s*[:=]\s*['\"]?[A-Za-z0-9\-_]{50,}"),
    ),
    (
        "Spotify access token assignment",
        re.compile(r"(?i)access_token['\"]?\s*[:=]\s*['\"]?[A-Za-z0-9\-_]{50,}"),
    ),
    ("Private key header", re.compile(r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("OpenAI-style secret key", re.compile(r"\bsk-[A-Za-z0-9]{32,}\b")),
)

SKIP_SELF = Path("scripts/check_secrets.py").as_posix()


def _scan_text(normalized_path: str, content: str) -> list[str]:
    findings: list[str] = []
    for line_no, line in enumerate(content.splitlines(), start=1):
        for label, pattern in SECRET_PATTERNS:
            if pattern.search(line):
                findings.append(f"{normalized_path}:{line_no}: possible secret ({label})")
    return findings


def scan_path(path_str: str) -> list[str]:
    """Return human-readable findings for a single file path."""
    normalized = path_str.replace("\\", "/")
    if normalized == SKIP_SELF:
        return []

    if FORBIDDEN_FILENAMES.search(normalized):
        return [f"{normalized}: forbidden secret-bearing filename"]

    path = Path(path_str)
    if not path.is_file():
        return []

    try:
        content = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return []

    return _scan_text(normalized, content)


def scan_git_history() -> list[str]:
    """Scan all tracked blobs across git history for forbidden filenames and secret patterns."""
    findings: list[str] = []
    rev_result = subprocess.run(
        ["git", "rev-list", "--all"],
        capture_output=True,
        text=True,
        check=False,
    )
    if rev_result.returncode != 0:
        return [f"git rev-list failed: {rev_result.stderr.strip()}"]

    scanned_blobs: set[str] = set()
    for commit in rev_result.stdout.splitlines():
        commit = commit.strip()
        if not commit:
            continue
        tree_result = subprocess.run(
            ["git", "ls-tree", "-r", commit],
            capture_output=True,
            text=True,
            check=False,
        )
        if tree_result.returncode != 0:
            continue

        for entry in tree_result.stdout.splitlines():
            if not entry:
                continue
            meta, _, rel_path = entry.partition("\t")
            parts = meta.split()
            if len(parts) < 3:
                continue
            blob_sha = parts[2]
            normalized = rel_path.replace("\\", "/")
            if normalized == SKIP_SELF:
                continue
            if FORBIDDEN_FILENAMES.search(normalized):
                findings.append(f"history:{normalized}: forbidden secret-bearing filename")
                continue
            if blob_sha in scanned_blobs:
                continue
            scanned_blobs.add(blob_sha)

            blob_result = subprocess.run(
                ["git", "cat-file", "-p", blob_sha],
                capture_output=True,
                check=False,
            )
            if blob_result.returncode != 0 or b"\x00" in blob_result.stdout[:4096]:
                continue
            text = blob_result.stdout.decode("utf-8", errors="ignore")
            findings.extend(_scan_text(f"history:{commit[:7]}:{normalized}", text))

    return sorted(set(findings))


def main(argv: list[str]) -> int:
    """CLI entrypoint. Pass --history to scan all git commits, or file paths to scan."""
    args = argv[1:]
    if args == ["--history"]:
        findings = scan_git_history()
    elif args:
        findings = [item for arg in args for item in scan_path(arg)]
    else:
        staged = subprocess.run(
            ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR"],
            capture_output=True,
            text=True,
            check=False,
        )
        paths = [line.strip() for line in staged.stdout.splitlines() if line.strip()]
        findings = [item for p in paths for item in scan_path(p)]

    if findings:
        print("Secret scan FAILED:", file=sys.stderr)
        for finding in findings:
            print(f"  - {finding}", file=sys.stderr)
        return 1

    print("Secret scan passed (0 findings).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
