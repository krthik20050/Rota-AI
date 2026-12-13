"""Score recorded dictation evaluations; standard library only, no provider calls."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path


def words(text: str) -> list[str]:
    return re.findall(r"\w+(?:['’]\w+)*", text.casefold())


def edit_distance(reference: list[str], actual: list[str]) -> int:
    previous = list(range(len(actual) + 1))
    for i, expected in enumerate(reference, 1):
        current = [i]
        for j, observed in enumerate(actual, 1):
            current.append(
                min(current[-1] + 1, previous[j] + 1, previous[j - 1] + (expected != observed))
            )
        previous = current
    return previous[-1]


def percentile(values: list[float], fraction: float) -> float | None:
    """Nearest-rank percentile; returns null rather than zero without samples."""
    if not values:
        return None
    return sorted(values)[max(0, math.ceil(fraction * len(values)) - 1)]


def load_rows(path: Path) -> list[dict]:
    rows = []
    ids = set()
    with path.open(encoding="utf-8") as source:
        for line_number, line in enumerate(source, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
                if not isinstance(row, dict):
                    raise ValueError("expected an object")
                for key in ("id", "app", "provider", "reference", "raw", "final"):
                    if not isinstance(row.get(key), str):
                        raise ValueError(f"{key} must be a string")
                if not all(row[key].strip() for key in ("id", "app", "provider")):
                    raise ValueError("id, app and provider must be nonempty")
                if row["id"] in ids:
                    raise ValueError("duplicate id")
                for key in ("delivery_attempted", "failure"):
                    if type(row.get(key)) is not bool:
                        raise ValueError(f"{key} must be boolean")
                if "receipt_confirmed" not in row or (
                    row["receipt_confirmed"] is not None
                    and type(row["receipt_confirmed"]) is not bool
                ):
                    raise ValueError("receipt_confirmed must be boolean or null")
                if row["receipt_confirmed"] is True and not row["delivery_attempted"]:
                    raise ValueError("a confirmed receipt requires a delivery attempt")
                if row.get("intent_verdict") not in ("pass", "fail", "not_reviewed"):
                    raise ValueError("intent_verdict must be pass, fail or not_reviewed")
                if "stop_to_paste_ms" not in row:
                    raise ValueError("stop_to_paste_ms is required (null when unavailable)")
                timing = row["stop_to_paste_ms"]
                if timing is not None:
                    if type(timing) not in (int, float) or not math.isfinite(timing) or timing < 0:
                        raise ValueError("stop_to_paste_ms must be finite, nonnegative or null")
                    if not row["delivery_attempted"]:
                        raise ValueError("stop-to-paste timing requires a delivery attempt")
                ids.add(row["id"])
                rows.append(row)
            except (ValueError, TypeError) as exc:
                raise ValueError(f"{path}:{line_number}: {exc}") from exc
    return rows


def summarize(rows: list[dict]) -> dict:
    references = [(row, words(row["reference"])) for row in rows]
    scored = [(row, ref) for row, ref in references if ref]
    word_count = sum(len(ref) for _, ref in scored)
    timings = [row["stop_to_paste_ms"] for row in rows if row["stop_to_paste_ms"] is not None]
    reviewed = sum(row["intent_verdict"] != "not_reviewed" for row in rows)
    result = {
        "sessions": len(rows),
        "reference_words": word_count,
        "wer_scored_sessions": len(scored),
        "empty_reference_sessions": len(rows) - len(scored),
        "delivery_attempted": sum(row["delivery_attempted"] for row in rows),
        "receipt_confirmed": sum(row["receipt_confirmed"] is True for row in rows),
        "receipt_failed": sum(row["receipt_confirmed"] is False for row in rows),
        "receipt_unknown": sum(row["receipt_confirmed"] is None for row in rows),
        "failures": sum(row["failure"] for row in rows),
        "failure_rate": sum(row["failure"] for row in rows) / len(rows) if rows else None,
        "latency_samples": len(timings),
        "stop_to_paste_ms_p50": percentile(timings, 0.50),
        "stop_to_paste_ms_p95": percentile(timings, 0.95),
        "intent_reviewed": reviewed,
        "intent_failed": sum(row["intent_verdict"] == "fail" for row in rows),
        "intent_failure_rate": (
            sum(row["intent_verdict"] == "fail" for row in rows) / reviewed if reviewed else None
        ),
    }
    for stage in ("raw", "final"):
        errors = sum(edit_distance(ref, words(row[stage])) for row, ref in scored)
        result[f"{stage}_word_errors"] = errors
        result[f"{stage}_wer"] = errors / word_count if word_count else None
        result[f"{stage}_empty_reference_insertions"] = sum(
            len(words(row[stage])) for row, ref in references if not ref
        )
    return result


def score(rows: list[dict]) -> dict:
    groups: dict[tuple[str, str], list[dict]] = {}
    for row in rows:
        groups.setdefault((row["app"], row["provider"]), []).append(row)
    return {
        "schema_version": 1,
        "overall": summarize(rows),
        "by_app_provider": [
            {"app": app, "provider": provider, **summarize(group)}
            for (app, provider), group in sorted(groups.items())
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="Recorded evaluation rows in JSONL format")
    args = parser.parse_args(argv)
    try:
        result = score(load_rows(args.input))
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
