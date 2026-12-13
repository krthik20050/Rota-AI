import importlib.util
import json
from pathlib import Path

import pytest

SPEC = importlib.util.spec_from_file_location(
    "dictation_benchmark", Path(__file__).parents[1] / "scripts/score_dictation_benchmark.py"
)
benchmark = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(benchmark)


def row(**changes):
    return {
        "id": "one",
        "app": "editor",
        "provider": "asr+rewrite",
        "reference": "one two",
        "raw": "one two",
        "final": "one two",
        "delivery_attempted": True,
        "receipt_confirmed": None,
        "failure": False,
        "stop_to_paste_ms": None,
        "intent_verdict": "not_reviewed",
        **changes,
    }


def test_word_errors_are_corpus_weighted_not_mean_session_scores():
    result = benchmark.score(
        [
            row(reference="one", raw="wrong", final="one"),
            row(id="two", reference="one two three", raw="one two three", final="one two"),
        ]
    )["overall"]
    assert result["raw_wer"] == 0.25
    assert result["final_wer"] == 0.25
    assert result["intent_failure_rate"] is None
    assert result["receipt_unknown"] == 2
    assert result["receipt_confirmed"] == 0


def test_distance_counts_insertions_deletions_substitutions_and_normalizes_case():
    assert benchmark.edit_distance(["a", "b", "c"], ["a", "x", "c", "d"]) == 2
    assert benchmark.edit_distance(["a", "b"], []) == 2
    assert benchmark.words("Hello, WORLD!") == ["hello", "world"]


def test_missing_latencies_are_excluded_and_group_failures_do_not_disappear():
    result = benchmark.score(
        [
            row(stop_to_paste_ms=10),
            row(id="two", stop_to_paste_ms=20, receipt_confirmed=True),
            row(id="three", app="terminal", delivery_attempted=False, failure=True),
        ]
    )
    overall = result["overall"]
    assert overall["latency_samples"] == 2
    assert overall["stop_to_paste_ms_p50"] == 10
    assert overall["stop_to_paste_ms_p95"] == 20
    assert overall["failure_rate"] == pytest.approx(1 / 3)
    assert result["by_app_provider"][1]["failure_rate"] == 1
    assert result["by_app_provider"][1]["stop_to_paste_ms_p95"] is None


def test_empty_reference_has_no_fake_wer_and_intent_verdict_is_independent():
    result = benchmark.score(
        [row(reference="", raw="hallucination", final="", intent_verdict="fail")]
    )["overall"]
    assert result["raw_wer"] is None
    assert result["raw_empty_reference_insertions"] == 1
    assert result["final_empty_reference_insertions"] == 0
    assert result["intent_failure_rate"] == 1
    assert benchmark.score([])["overall"]["failure_rate"] is None


@pytest.mark.parametrize(
    "changes",
    [
        {"stop_to_paste_ms": -1},
        {"stop_to_paste_ms": float("nan")},
        {"receipt_confirmed": True, "delivery_attempted": False},
        {"failure": "false"},
        {"intent_verdict": "guessed"},
    ],
)
def test_invalid_observations_fail_with_line_number(tmp_path, changes):
    source = tmp_path / "rows.jsonl"
    source.write_text(json.dumps(row(**changes)) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match=":1:"):
        benchmark.load_rows(source)


def test_cli_scores_file_and_rejects_duplicate_ids(tmp_path, capsys):
    source = tmp_path / "rows.jsonl"
    source.write_text(json.dumps(row()) + "\n", encoding="utf-8")
    assert benchmark.main([str(source)]) == 0
    assert json.loads(capsys.readouterr().out)["overall"]["sessions"] == 1
    source.write_text((json.dumps(row()) + "\n") * 2, encoding="utf-8")
    assert benchmark.main([str(source)]) == 2
    assert "duplicate id" in capsys.readouterr().err
