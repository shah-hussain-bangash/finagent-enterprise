"""Local-only document processor; does not run workflows or deliver notifications.

Run with ``python -m finagent.documents.worker --once --document-id UUID``.
Only eligible versions of the selected document are processed.
"""

from __future__ import annotations

import argparse
import json
import uuid
from collections import Counter

from finagent.core.config import LOCAL_ONLY_ENVIRONMENTS, get_settings
from finagent.database.session import session_factory
from finagent.documents.runtime import build_ocr_provider, build_store, sandbox_config
from finagent.services.document_service.processing import ProcessingConfig, process_pending


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Process pending documents in a local or test environment.")
    parser.add_argument("--once", action="store_true", required=True, help="Process one batch and exit")
    parser.add_argument(
        "--document-id", type=uuid.UUID, required=True, help="Process only this document UUID"
    )
    args = parser.parse_args(argv)
    settings = get_settings()
    if settings.environment not in LOCAL_ONLY_ENVIRONMENTS:
        parser.error("document-only processing is limited to local and test environments")
    factory = session_factory(settings.database_url.get_secret_value(), settings.database_auth_mode)
    store = build_store(settings)
    config = ProcessingConfig(
        sandbox_config(settings), settings.document_max_attempts, ocr=build_ocr_provider(settings)
    )
    results = process_pending(factory, store, config, document_id=args.document_id)
    failures = sum(status == "ERROR" for _, status in results)
    counts = dict(Counter(status for _, status in results))
    summary = {"documents_attempted": len(results), "processing_errors": failures, "statuses": counts}
    print(json.dumps(summary))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
