#!/usr/bin/env bash
# Build the app images with Kiri Forge (kfg) for compose.yml.
#
#   scripts/build-images.sh                  # backend, classifier, frontend
#   scripts/build-images.sh backend          # one or more services
#
# kfg hands the build to the Kiri engine, so the images land in the store
# that `kiri compose` runs from. compose.yml never builds or pulls them.
set -euo pipefail

cd "$(dirname "$0")/.."

if ! command -v kfg >/dev/null 2>&1; then
  echo "kfg not found. Install Kiri Forge (kiri forge update) or add ~/.kiri/bin to PATH." >&2
  exit 1
fi

services=("$@")
if [ ${#services[@]} -eq 0 ]; then
  services=(backend classifier frontend)
fi

for service in "${services[@]}"; do
  case "$service" in
    backend|classifier|frontend) ;;
    *) echo "Unknown service: $service (expected backend, classifier, or frontend)" >&2; exit 1 ;;
  esac
  echo "==> kfg build balance-$service:local"
  kfg build -t "balance-$service:local" "./$service"
done
