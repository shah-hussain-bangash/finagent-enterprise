"""Review drift includes evidence quality, not just the payload hash."""

import uuid
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from finagent.services.review_service.review import snapshot_drift


@pytest.mark.parametrize("field", ["freshness", "completeness"])
def test_snapshot_drift_detects_quality_change_with_identical_content(field: str) -> None:
    reviewed = SimpleNamespace(
        source_type="TRANSACTIONS",
        source_ref="synthetic",
        content_hash="same",
        freshness="FRESH",
        completeness="COMPLETE",
    )
    current = SimpleNamespace(**vars(reviewed))
    ids = (uuid.uuid4(), uuid.uuid4(), uuid.uuid4())
    with (
        patch("finagent.services.review_service.review.snapshot_items", return_value=[reviewed]),
        patch("finagent.services.review_service.review.current_items", return_value=[current]),
    ):
        assert snapshot_drift(None, *ids) == []  # type: ignore[arg-type]
        setattr(current, field, "STALE" if field == "freshness" else "INCOMPLETE")
        assert snapshot_drift(None, *ids) == ["CHANGED:TRANSACTIONS"]  # type: ignore[arg-type]
