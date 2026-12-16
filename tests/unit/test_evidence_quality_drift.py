"""Review drift includes evidence quality, not just the payload hash."""

import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from finagent.services.review_service.review import snapshot_drift


@pytest.mark.parametrize("field", ["freshness", "completeness", "source_system", "classification"])
def test_snapshot_drift_detects_quality_change_with_identical_content(
    field: str,
) -> None:
    reviewed = SimpleNamespace(
        source_type="TRANSACTIONS",
        source_ref="synthetic",
        content_hash="same",
        source_system="original-source",
        classification="RESTRICTED",
        as_of=datetime(2026, 1, 1, tzinfo=UTC),
        freshness="FRESH",
        completeness="COMPLETE",
    )
    current = SimpleNamespace(**vars(reviewed))
    ids = (uuid.uuid4(), uuid.uuid4(), uuid.uuid4())
    with (
        patch(
            "finagent.services.review_service.review.snapshot_items",
            return_value=[reviewed],
        ),
        patch(
            "finagent.services.review_service.review.current_items",
            return_value=[current],
        ),
    ):
        assert snapshot_drift(None, *ids) == []  # type: ignore[arg-type]
        setattr(
            current,
            field,
            {
                "freshness": "STALE",
                "completeness": "INCOMPLETE",
                "source_system": "new-source",
                "classification": "CONFIDENTIAL",
            }[field],
        )
        assert snapshot_drift(None, *ids) == ["CHANGED:TRANSACTIONS"]  # type: ignore[arg-type]


@pytest.mark.parametrize("days", [-1, 0, 1, None])
def test_snapshot_drift_detects_timestamp_regression(days: int | None) -> None:
    date = datetime(2026, 1, 1, tzinfo=UTC)
    old = SimpleNamespace(
        source_type="TRANSACTIONS",
        source_ref="x",
        content_hash="same",
        freshness="FRESH",
        completeness="COMPLETE",
        source_system="bank",
        classification="RESTRICTED",
        as_of=date,
    )
    new = SimpleNamespace(**vars(old))
    new.as_of = date + timedelta(days=days) if days is not None else None
    with (
        patch("finagent.services.review_service.review.snapshot_items", return_value=[old]),
        patch("finagent.services.review_service.review.current_items", return_value=[new]),
    ):
        result = snapshot_drift(None, uuid.uuid4(), uuid.uuid4(), uuid.uuid4())  # type: ignore[arg-type]
    assert result == (["CHANGED:TRANSACTIONS"] if days is None or days < 0 else [])
