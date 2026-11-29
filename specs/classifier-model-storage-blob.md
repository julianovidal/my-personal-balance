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

The Blob SDK `vercel-blob==0.6.2` (MIT) is a regular dependency, so Vercel's default install from `uv.lock` includes it. The classifier Docker image skips it, along with the Vercel-only packages it pulls in:

```dockerfile
RUN uv sync --frozen --no-cache \
    --no-install-package vercel-blob \
    --no-install-package vercel-headers \
    --no-install-package vercel-internal-core \
    --no-install-package vercel-oidc
```

A plain `uv sync` on a developer machine still installs it. The SDK is imported only when `MODEL_STORAGE=BLOB`. With `BLOB` set and the SDK missing, as in the Docker image, the service fails at startup with a message naming the package, not on the first train.

### Rejected: an optional extra installed by `vercel.json`

The first version made the SDK an optional `vercel` extra and set `installCommand` to `uv sync --frozen --no-dev --extra vercel`. Vercel honored the command, but a custom install command turns off Vercel's Python bundle optimization, and the build failed:

```
Error: [LAMBDA_SIZE_EXCEEDED] Total bundle size (273.51 MB) exceeds the maximum function size (225 MB).
A custom install command prevents Vercel from optimizing your function bundle size automatically.
```

With the default install, Vercel reports "Bundle size (266.60 MB) exceeds the standard size; optimizing dependencies" and the deploy succeeds. scikit-learn and scipy need that optimization, so the classifier must keep Vercel's default install command.

## Compose

Compose runs the classifier with `MODEL_STORAGE=LOCAL` and `MODEL_DATA_DIR=/models`, a named volume `classifier_models`. Models survive container rebuilds and `down`/`up`, and no longer land in the bind-mounted `classifier/data`. `kiri compose down -v` deletes them.

The Dockerfile no longer copies `data/` into the image, so local `.joblib` files are never baked into it. Local runs without compose still default to `MODEL_DATA_DIR=data`.

Existing models in `classifier/data` are not moved automatically. Copy them into the volume once, or retrain:

```bash
kiri cp classifier/data/. balance-classifier:/models/
```

## Caveats

- Blobs are written with `cache_control_max_age=60` instead of the one-month default. Vercel documents that an overwritten blob can be served stale for up to 60 seconds, so for about a minute after a retrain, predict may still use the previous model.
- Models in Blob are not migrated from local files. Retrain each account once after switching.
- Two trains of the same account at once both write the same pathname; the last write wins. That is the same as `LOCAL`.
