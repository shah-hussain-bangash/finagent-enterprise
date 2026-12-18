"""Metadata-only presence checks are not proof of permanent erasure."""

from __future__ import annotations

import uuid
from pathlib import Path
from unittest.mock import Mock

import pytest

from finagent.core.crypto import Encryptor
from finagent.documents.storage import AzureBlobStore, BlobPresence, LocalBlobStore, new_key


def test_local_probe_distinguishes_present_absent_and_unavailable(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    root = tmp_path / "storage"
    root.mkdir()
    store = LocalBlobStore(root, Encryptor(b"k" * 32))
    key = new_key(uuid.uuid4(), "documents")
    assert store.probe_current(key) == BlobPresence.ABSENT
    store.put(key, b"synthetic")
    assert store.probe_current(key) == BlobPresence.PRESENT
    monkeypatch.setattr(store, "_path", Mock(side_effect=PermissionError("unavailable")))
    assert store.probe_current(key) == BlobPresence.UNKNOWN


def test_local_probe_never_treats_missing_root_as_absent(tmp_path: Path) -> None:
    store = LocalBlobStore(tmp_path / "unavailable", Encryptor(b"k" * 32))
    assert store.probe_current(new_key(uuid.uuid4(), "documents")) == BlobPresence.UNKNOWN
    with pytest.raises(ValueError):
        store.probe_current("invalid-key")


def test_azure_probe_treats_missing_and_service_errors_as_unknown() -> None:
    exceptions = pytest.importorskip("azure.core.exceptions")
    store = AzureBlobStore.__new__(AzureBlobStore)
    store._container = Mock()
    blob = store._container.get_blob_client.return_value
    key = new_key(uuid.uuid4(), "documents")
    assert store.probe_current(key) == BlobPresence.PRESENT
    for error in (exceptions.ResourceNotFoundError(), exceptions.ServiceRequestError("unavailable")):
        blob.get_blob_properties.side_effect = error
        assert store.probe_current(key) == BlobPresence.UNKNOWN
    with pytest.raises(ValueError):
        store.probe_current("invalid-key")
