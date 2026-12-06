from __future__ import annotations

import json
from pathlib import Path

from scout.pipeline.contracts import PublicationGate, RawCandidate, SearchTask, VerificationResult
from scout.pipeline.fixture_oracle import classify_fixture
from scout.pipeline.queries import BASE_LI_WORDS, QUERY_CATALOG
from scout.pipeline.raw_store import candidates_from_search_tasks, ingest_poland_manifest
from scout.search_b import LI_WORDS

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "verifier"


def test_base_queries_wired_into_li_words():
    for word in BASE_LI_WORDS:
        assert word in LI_WORDS
    assert ("Q01", "Senior QA", "required") in QUERY_CATALOG
    assert ("Q02", "QA Engineer", "required") in QUERY_CATALOG


def test_publication_gate_defaults():
    gate = PublicationGate()
    accept = VerificationResult(candidate_key="a", decision="ACCEPT", availability_status="OPEN")
    review = VerificationResult(candidate_key="b", decision="REVIEW", availability_status="OPEN")
    closed = VerificationResult(candidate_key="c", decision="REJECT", availability_status="CLOSED")
    assert gate.evaluate(accept)[0] is True
    assert gate.evaluate(review)[0] is False
    assert gate.evaluate(closed)[0] is False
    assert gate.evaluate(accept, channel="posts", url="https://example.com")[0] is False
    assert gate.evaluate(accept, channel="posts", url="https://www.linkedin.com/posts/x")[0] is True


def test_raw_candidates_merge_matched_queries():
    tasks = [
        SearchTask(run_id="r1", query_id="Q01", query="Senior QA", requested_country="Poland", unique_ids=["1", "2"], coverage="PARTIAL"),
        SearchTask(run_id="r1", query_id="Q02", query="QA Engineer", requested_country="Poland", unique_ids=["2", "3"], coverage="PARTIAL"),
    ]
    rows = candidates_from_search_tasks(tasks)
    by_id = {r.source_job_id: r for r in rows}
    assert set(by_id) == {"1", "2", "3"}
    assert by_id["2"].matched_queries == ["Q01", "Q02"]
    assert isinstance(by_id["1"], RawCandidate)


def test_ingest_poland_manifest_writes_raw():
    path, summary = ingest_poland_manifest()
    assert path.exists()
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["count"] == summary["unique_candidates"]
    assert summary["unique_candidates"] >= 90
    assert summary["multi_query"] > 0


def test_verifier_fixtures_match_oracle_expectations():
    files = sorted(FIXTURES.glob("*.json"))
    assert len(files) >= 5
    for path in files:
        row = json.loads(path.read_text(encoding="utf-8"))
        got = classify_fixture(row)
        expected = row["expected"]
        assert got.decision == expected["decision"], path.name
        assert got.role_family == expected["role_family"], path.name
        assert got.seniority == expected["seniority"], path.name
        assert got.availability_status == expected["availability_status"], path.name
        for code in expected.get("reason_codes") or []:
            assert code in got.reason_codes, path.name
