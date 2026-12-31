"""Snapshot encoding for engine state.

A snapshot is a plain JSON serializable dict holding the active
documents plus a format version and a content checksum. Restore paths
validate the version and checksum when present so a truncated or
hand edited snapshot fails loudly instead of silently ranking a
partial catalog.
"""

import hashlib
import json

from app.documents import clone_document, normalize_documents
from app.errors import ValidationError

SNAPSHOT_VERSION = 2


def _checksum(documents):
    payload = json.dumps(documents, sort_keys=True,
                         separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def encode_state(documents, metadata=None):
    entries = [clone_document(doc) for doc in documents]
    entries.sort(key=lambda doc: doc["id"])
    state = {
        "version": SNAPSHOT_VERSION,
        "documents": entries,
        "checksum": _checksum(entries),
    }
    if metadata:
        state["metadata"] = dict(metadata)
    return state


def decode_state(state):
    if not isinstance(state, dict):
        raise ValidationError("snapshot must be an object")
    version = state.get("version", 1)
    if version not in (1, SNAPSHOT_VERSION):
        raise ValidationError("unsupported snapshot version %r" % (version,))
    documents = normalize_documents(state.get("documents", []))
    expected = state.get("checksum")
    if expected is not None:
        entries = [clone_document(doc) for doc in documents]
        entries.sort(key=lambda doc: doc["id"])
        if _checksum(entries) != expected:
            raise ValidationError("snapshot checksum mismatch")
    return documents


def state_summary(state):
    documents = state.get("documents", []) if isinstance(state, dict) else []
    return {
        "version": state.get("version") if isinstance(state, dict) else None,
        "documents": len(documents),
        "checksum": state.get("checksum") if isinstance(state, dict) else None,
    }
