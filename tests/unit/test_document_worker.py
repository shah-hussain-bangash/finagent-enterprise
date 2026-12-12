from __future__ import annotations

import uuid
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from finagent.documents import worker


def test_local_document_worker_processes_only_documents(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = SimpleNamespace(
        environment="local",
        database_url=SimpleNamespace(get_secret_value=lambda: "test"),
        database_auth_mode="password",
        document_max_attempts=3,
    )
    processor = Mock(return_value=[("synthetic-version", "PARSED")])
    monkeypatch.setattr(worker, "get_settings", lambda: settings)
    monkeypatch.setattr(worker, "session_factory", lambda *_: "factory")
    monkeypatch.setattr(worker, "build_store", lambda *_: "store")
    monkeypatch.setattr(worker, "sandbox_config", lambda *_: "sandbox")
    monkeypatch.setattr(worker, "build_ocr_provider", lambda *_: "ocr")
    monkeypatch.setattr(worker, "process_pending", processor)
    document_id = uuid.uuid4()
    assert worker.main(["--once", "--document-id", str(document_id)]) == 0
    assert processor.call_count == 1
    assert processor.call_args.args[:2] == ("factory", "store")
    assert processor.call_args.kwargs["document_id"] == document_id


def test_document_worker_rejects_non_local_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(worker, "get_settings", lambda: SimpleNamespace(environment="production"))
    processor = Mock()
    monkeypatch.setattr(worker, "process_pending", processor)
    with pytest.raises(SystemExit):
        worker.main(["--once", "--document-id", str(uuid.uuid4())])
    processor.assert_not_called()
