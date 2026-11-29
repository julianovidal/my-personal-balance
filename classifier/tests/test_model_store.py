"""Saving and loading model bundles in app/services/model_store.py."""

import io
import logging
import sys
from types import SimpleNamespace

import joblib
import pytest
from pydantic import ValidationError

from app.core.config import Settings, settings
from app.services import model_store
from app.services.training import predict_with_confidence, train_model
from tests.fixtures import GROCERIES, training_rows


@pytest.fixture(autouse=True)
def model_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "model_storage", "LOCAL")
    monkeypatch.setattr(settings, "model_data_dir", str(tmp_path))
    return tmp_path


def model_file(model_dir, user_id=1, account_id=7):
    return model_dir / f"model_user_{user_id}_account_{account_id}.joblib"


def test_missing_model_is_none():
    assert model_store.load_model_bundle(user_id=1, account_id=7) is None


def test_saved_bundle_round_trips_and_still_predicts(model_dir):
    bundle = train_model(training_rows(), user_id=1, account_id=7)["bundle"]

    model_store.save_model_bundle(user_id=1, account_id=7, bundle=bundle)
    loaded = model_store.load_model_bundle(user_id=1, account_id=7)

    assert model_file(model_dir).exists()
    assert loaded["metadata"] == bundle["metadata"]
    assert predict_with_confidence(loaded, ["COMPRA MERCADONA 9999"])[0] == [GROCERIES]


def test_models_are_kept_per_user_and_account(model_dir):
    bundle = train_model(training_rows(), user_id=1, account_id=7)["bundle"]
    model_store.save_model_bundle(user_id=1, account_id=7, bundle=bundle)

    assert model_store.load_model_bundle(user_id=2, account_id=7) is None
    assert model_store.load_model_bundle(user_id=1, account_id=8) is None


@pytest.mark.parametrize(
    "content",
    [
        b"",  # truncated to nothing
        b"not a pickle at all",
        b"\x80\x05\x95\x10\x00\x00\x00",  # pickle header, then cut off
        # A pickle that references a class that no longer exists, as happens
        # when a library moves or renames something between versions.
        b"\x80\x04\x95\x1f\x00\x00\x00\x00\x00\x00\x00\x8c\x08sklearn_\x94\x8c\x07Removed\x94\x93\x94.",
    ],
    ids=["empty", "garbage", "truncated", "missing-class"],
)
def test_unloadable_model_counts_as_missing_and_is_logged(model_dir, caplog, content):
    model_file(model_dir).write_bytes(content)

    with caplog.at_level(logging.WARNING, logger="app.services.model_store"):
        assert model_store.load_model_bundle(user_id=1, account_id=7) is None

    assert "user 1 account 7" in caplog.text
    assert model_file(model_dir).exists()  # left for retraining to overwrite


def test_retraining_replaces_an_unloadable_model(model_dir):
    model_file(model_dir).write_bytes(b"not a pickle at all")
    bundle = train_model(training_rows(), user_id=1, account_id=7)["bundle"]

    model_store.save_model_bundle(user_id=1, account_id=7, bundle=bundle)

    assert model_store.load_model_bundle(user_id=1, account_id=7)["metadata"] == bundle["metadata"]


# --- MODEL_STORAGE=BLOB -----------------------------------------------------
# These tests never reach the Blob service: they swap in a fake with the same
# call shapes as vercel.blob.sync (put_blob, get_blob) and its not-found error.


class FakeBlobNotFound(Exception):
    pass


class FakeBlobSync:
    def __init__(self):
        self.blobs: dict[str, bytes] = {}
        self.puts: list[dict] = []

    def put_blob(self, pathname, body, *, access, content_type=None, allow_overwrite=False, cache_control_max_age=None):
        if pathname in self.blobs and not allow_overwrite:
            raise AssertionError("overwrite without allow_overwrite")
        self.puts.append(
            {"pathname": pathname, "access": access, "content_type": content_type, "cache_control_max_age": cache_control_max_age}
        )
        self.blobs[pathname] = bytes(body)

    def get_blob(self, pathname, *, access):
        assert access == "private"
        if pathname not in self.blobs:
            raise FakeBlobNotFound(pathname)
        return SimpleNamespace(body=self.blobs[pathname])


@pytest.fixture
def blob(monkeypatch):
    fake = FakeBlobSync()
    monkeypatch.setattr(settings, "model_storage", "BLOB")
    monkeypatch.setattr(model_store, "_blob_api", lambda: (fake, FakeBlobNotFound))
    return fake


BLOB_PATHNAME = "models/model_user_1_account_7.joblib"


def test_blob_bundle_round_trips_privately_and_still_predicts(blob, model_dir):
    bundle = train_model(training_rows(), user_id=1, account_id=7)["bundle"]

    model_store.save_model_bundle(user_id=1, account_id=7, bundle=bundle)
    loaded = model_store.load_model_bundle(user_id=1, account_id=7)

    assert blob.puts == [
        {"pathname": BLOB_PATHNAME, "access": "private", "content_type": "application/octet-stream", "cache_control_max_age": 60}
    ]
    assert not model_file(model_dir).exists()  # nothing written locally
    assert loaded["metadata"] == bundle["metadata"]
    assert predict_with_confidence(loaded, ["COMPRA MERCADONA 9999"])[0] == [GROCERIES]


def test_blob_bundle_is_compressed(blob):
    bundle = train_model(training_rows(), user_id=1, account_id=7)["bundle"]
    uncompressed = io.BytesIO()
    joblib.dump(bundle, uncompressed)

    model_store.save_model_bundle(user_id=1, account_id=7, bundle=bundle)

    assert len(blob.blobs[BLOB_PATHNAME]) < uncompressed.tell()


def test_blob_missing_model_is_none(blob):
    assert model_store.load_model_bundle(user_id=1, account_id=7) is None


def test_blob_models_are_kept_per_user_and_account(blob):
    bundle = train_model(training_rows(), user_id=1, account_id=7)["bundle"]
    model_store.save_model_bundle(user_id=1, account_id=7, bundle=bundle)

    assert model_store.load_model_bundle(user_id=2, account_id=7) is None
    assert model_store.load_model_bundle(user_id=1, account_id=8) is None


def test_blob_retraining_overwrites_the_model(blob):
    bundle = train_model(training_rows(), user_id=1, account_id=7)["bundle"]
    blob.blobs[BLOB_PATHNAME] = b"not a pickle at all"

    model_store.save_model_bundle(user_id=1, account_id=7, bundle=bundle)

    assert model_store.load_model_bundle(user_id=1, account_id=7)["metadata"] == bundle["metadata"]


def test_blob_unloadable_model_counts_as_missing_and_is_logged(blob, caplog):
    blob.blobs[BLOB_PATHNAME] = b"not a pickle at all"

    with caplog.at_level(logging.WARNING, logger="app.services.model_store"):
        assert model_store.load_model_bundle(user_id=1, account_id=7) is None

    assert "user 1 account 7" in caplog.text
    assert BLOB_PATHNAME in caplog.text


def test_blob_service_errors_are_not_hidden_as_missing_models(blob, monkeypatch):
    def unavailable(pathname, *, access):
        raise ConnectionError("blob service unavailable")

    monkeypatch.setattr(blob, "get_blob", unavailable)

    with pytest.raises(ConnectionError):
        model_store.load_model_bundle(user_id=1, account_id=7)


def test_blob_without_the_sdk_fails_at_startup_naming_the_package(monkeypatch):
    monkeypatch.setattr(settings, "model_storage", "BLOB")
    monkeypatch.setitem(sys.modules, "vercel.blob", None)  # makes the import fail

    with pytest.raises(RuntimeError, match="vercel-blob"):
        model_store.check_storage()


def test_local_storage_needs_no_sdk(monkeypatch):
    """The Docker image skips the SDK and runs with LOCAL."""
    monkeypatch.setitem(sys.modules, "vercel.blob", None)

    model_store.check_storage()  # does not raise


@pytest.mark.parametrize("raw, expected", [("LOCAL", "LOCAL"), ("blob", "BLOB"), (" Blob ", "BLOB")])
def test_model_storage_setting_is_case_insensitive(raw, expected):
    assert Settings(model_storage=raw, _env_file=None).model_storage == expected


def test_model_storage_rejects_unknown_backends():
    with pytest.raises(ValidationError):
        Settings(model_storage="S3", _env_file=None)
