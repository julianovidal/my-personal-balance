# Classifier model storage: local files or Vercel Blob

## Problem

On Vercel, training fails while saving the model:

```
File "app/services/model_store.py", line 20, in save_model_bundle
    joblib.dump(bundle, path)
OSError: [Errno 30] Read-only file system: 'data/model_user_1_account_1.joblib'
```

Vercel functions cannot write to their deployment directory. `/tmp` is writable but belongs to one function instance and is wiped on cold start, so a model saved there is missing on the next instance and predict keeps answering "retrain first".

## Change

A `MODEL_STORAGE` setting picks where model bundles live:

| Value | Storage | Used by |
| --- | --- | --- |
| `LOCAL` (default) | joblib files in `MODEL_DATA_DIR`, as before | compose, local runs, tests |
| `BLOB` | a **private** Vercel Blob store | Vercel deployments |

- The value is case-insensitive. Anything else fails at startup.
- `LOCAL` behaves exactly as before: same paths, same uncompressed files.
- `BLOB` keeps one blob per user and account at `models/model_user_{user_id}_account_{account_id}.joblib`, compressed with joblib `compress=3` (a 9.4 MB bundle becomes about 3.5 MB). Retraining overwrites it.
- Blobs are written and read with `access="private"`. Bundles include the retrieval index, which holds normalized transaction descriptions, so they must never be in a public store.
- Credentials come from `BLOB_READ_WRITE_TOKEN`, which Vercel sets when a Blob store is connected to the project.

Loading follows the same rules in both modes. A missing model returns no bundle, so predict answers "retrain first". So does a model that fails to unpickle, with a logged warning. A Blob service or credentials error is not treated as a missing model: it surfaces as a 500, because asking the user to retrain would not fix it.

## Dependency

The Blob SDK `vercel-blob` (MIT) is an optional extra, `vercel`, so compose images and local `uv sync` do not install it:

```toml
[project.optional-dependencies]
vercel = ["vercel-blob==0.6.2"]
```

`classifier/vercel.json` sets the Vercel install command to `uv sync --frozen --extra vercel`. The SDK is imported only when `MODEL_STORAGE=BLOB`. With `BLOB` set and the SDK missing, the service fails at startup with a message naming the extra, not on the first train.

Vercel's Python docs only describe installing `[project].dependencies`, so whether the override is honored is checked on a preview deploy before merging. If it is not, `vercel-blob` becomes a regular dependency and the Dockerfile skips it with `--no-install-package vercel-blob`.

## Caveats

- Blobs are written with `cache_control_max_age=60` instead of the one-month default. Vercel documents that an overwritten blob can be served stale for up to 60 seconds, so for about a minute after a retrain, predict may still use the previous model.
- Models in Blob are not migrated from local files. Retrain each account once after switching.
- Two trains of the same account at once both write the same pathname; the last write wins. That is the same as `LOCAL`.
