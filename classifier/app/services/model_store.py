"""Save and load model bundles per user and account.

`settings.model_storage` picks the backend (specs/classifier-model-storage-blob.md):

- LOCAL: joblib files in `settings.model_data_dir`.
- BLOB: compressed joblib bytes in a private Vercel Blob store. The SDK is
  imported only in this mode; the Docker image does not install it.
"""

import io
import logging
from pathlib import Path
from types import ModuleType
from typing import Any

import joblib

from app.core.config import settings

logger = logging.getLogger(__name__)

BLOB_PREFIX = "models/"
BLOB_COMPRESS = 3
# The service default is one month. Keep it short so a retrained model is
# picked up quickly after an overwrite.
BLOB_CACHE_MAX_AGE_SECONDS = 60


def _model_name(user_id: int, account_id: int) -> str:
    return f"model_user_{user_id}_account_{account_id}.joblib"


def _model_path(user_id: int, account_id: int) -> Path:
    model_dir = Path(settings.model_data_dir)
    model_dir.mkdir(parents=True, exist_ok=True)
    return model_dir / _model_name(user_id, account_id)


def _blob_pathname(user_id: int, account_id: int) -> str:
    return BLOB_PREFIX + _model_name(user_id, account_id)


def _blob_api() -> tuple[ModuleType, type[Exception]]:
    """Return the sync Blob SDK and its not-found error, or explain how to install it."""
    try:
        from vercel.blob import sync
        from vercel.blob.errors import BlobNotFoundError
    except ImportError as exc:
        raise RuntimeError(
            "MODEL_STORAGE=BLOB needs the Vercel Blob SDK (vercel-blob), which the "
            "Docker image skips. Run `uv sync` without --no-install-package vercel-blob, "
            "or use MODEL_STORAGE=LOCAL."
        ) from exc
    return sync, BlobNotFoundError


def check_storage() -> None:
    """Fail at startup when the configured backend cannot work."""
    if settings.model_storage == "BLOB":
        _blob_api()


def save_model_bundle(*, user_id: int, account_id: int, bundle: dict[str, Any]) -> None:
    if settings.model_storage == "BLOB":
        sync, _ = _blob_api()
        buffer = io.BytesIO()
        joblib.dump(bundle, buffer, compress=BLOB_COMPRESS)
        sync.put_blob(
            _blob_pathname(user_id, account_id),
            buffer.getvalue(),
            access="private",
            content_type="application/octet-stream",
            allow_overwrite=True,
            cache_control_max_age=BLOB_CACHE_MAX_AGE_SECONDS,
        )
        return

    joblib.dump(bundle, _model_path(user_id, account_id))


def load_model_bundle(*, user_id: int, account_id: int) -> dict[str, Any] | None:
    """Return the saved bundle, or None when the account has no usable model.

    A model that cannot be loaded counts as no model, so predict asks the user
    to retrain instead of failing with a 500. scikit-learn does not promise that
    models pickled by one version load in another, so this is expected after a
    scikit-learn upgrade. Unpickling can fail in many ways (UnpicklingError,
    EOFError, AttributeError or ModuleNotFoundError for moved classes, ...), so
    any exception counts.

    In BLOB mode, service and credential errors are raised: retraining would
    not fix them.
    """
    if settings.model_storage == "BLOB":
        sync, not_found = _blob_api()
        pathname = _blob_pathname(user_id, account_id)
        try:
            source: Any = io.BytesIO(sync.get_blob(pathname, access="private").body)
        except not_found:
            return None
        location = f"blob {pathname}"
    else:
        path = _model_path(user_id, account_id)
        if not path.exists():
            return None
        source = path
        location = str(path)

    try:
        return joblib.load(source)
    except Exception:
        logger.warning(
            "Ignoring unloadable model for user %s account %s at %s; retrain to replace it",
            user_id,
            account_id,
            location,
            exc_info=True,
        )
        return None
