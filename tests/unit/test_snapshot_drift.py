"""Evidence removed from the current set must not escape review checks."""

import uuid
from types import SimpleNamespace

from finagent.services.review_service import review


def test_snapshot_drift_detects_removed_changed_and_new_sources(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    def item(source: str, reference: str, digest: str) -> SimpleNamespace:
        return SimpleNamespace(
            source_type=source,
            source_ref=reference,
            content_hash=digest,
            source_system="synthetic",
            classification="RESTRICTED",
            as_of=None,
            freshness="FRESH",
            completeness="COMPLETE",
        )

    recorded = [
        item("DOCUMENT_EXTRACTION", "removed", "a"),
        item("SANCTIONS_SUMMARY", "same", "b"),
    ]
    current = [
        item("SANCTIONS_SUMMARY", "same", "c"),
        item("KYC_DOCUMENT_LIST", "new", "d"),
    ]
    monkeypatch.setattr(review, "snapshot_items", lambda *_args: recorded)
    monkeypatch.setattr(review, "current_items", lambda *_args: current)

    assert review.snapshot_drift(None, uuid.uuid4(), uuid.uuid4(), uuid.uuid4()) == [  # type: ignore[arg-type]
        "CHANGED:SANCTIONS_SUMMARY",
        "NEW:KYC_DOCUMENT_LIST",
        "REMOVED:DOCUMENT_EXTRACTION",
    ]
