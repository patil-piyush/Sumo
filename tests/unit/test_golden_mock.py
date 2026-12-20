"""Deterministic CI test running all 36 golden cases via FakeProvider + mocked Spotify."""

from __future__ import annotations

import json
from pathlib import Path

from scripts.run_golden import DEFAULT_CASES_PATH, run_suite


def test_golden_suite_has_30_to_40_cases_and_passes_with_fake_provider() -> None:
    payload = json.loads(Path(DEFAULT_CASES_PATH).read_text(encoding="utf-8"))
    cases = payload["cases"]
    assert 30 <= len(cases) <= 40

    report = run_suite(cases, provider_kind="fake", model="fake-tool-model", mode="mock")
    assert report["total"] == len(cases)
    assert report["failed"] == 0, f"Failures: {report['failure_categories']}"
    assert report["pass_rate"] == 100.0
