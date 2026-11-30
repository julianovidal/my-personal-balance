# Build images with Kiri Forge

## Why

`kiri compose up --build` builds the three app images through Docker Compose, which hands them to BuildKit. Kiri ships its own build engine, Kiri Forge (`kfg`), and the local images should come from it.

## What changes

- `compose.yml` no longer builds anything. `backend`, `classifier`, and `frontend` each name a prebuilt image with `pull_policy: never`:

  | Service | Image | Container |
  | --- | --- | --- |
  | backend | `balance-backend:local` | `balance-api` |
  | classifier | `balance-classifier:local` | `balance-classifier` |
  | frontend | `balance-frontend:local` | `balance-web` |

- `scripts/build-images.sh` builds them with `kfg build -t balance-<service>:local ./<service>`. With no arguments it builds all three; it also takes service names (`backend`, `classifier`, `frontend`) and rejects anything else.
- `kfg build` delegates to the Kiri engine, so the images land in the store `kiri compose` reads. `--standalone` is not used: its images are invisible to compose.
- The Dockerfiles do not change. Forge builds all three without falling back to BuildKit.

## Workflow

```bash
scripts/build-images.sh
kiri compose -f compose.yml up
```

Source is still bind-mounted, so code edits need no rebuild. Rebuild a service's image after changing its dependencies (`pyproject.toml`/`uv.lock`, `package.json`/`pnpm-lock.yaml`) or its `Dockerfile`, then recreate the container:

```bash
scripts/build-images.sh backend
kiri compose -f compose.yml up -d backend
```

If an image is missing, compose fails instead of pulling or building; run the script first.

## Verification

- `scripts/build-images.sh` builds all three images, with no BuildKit fallback line.
- `kiri compose -f compose.yml up -d` starts all four containers from the `:local` images.
- `http://localhost:8000/docs`, `http://localhost:8001/health`, and `http://localhost:5173` return 200.

## Out of scope

Vercel builds, which do not use the Dockerfiles.
