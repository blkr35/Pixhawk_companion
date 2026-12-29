#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

podman build --platform linux/arm64 \
  -t pixhawk-companion/camera-publisher:latest \
  "${ROOT}/images/camera-publisher"

podman build --platform linux/arm64 \
  -t pixhawk-companion/overlay:latest \
  "${ROOT}/images/overlay"

if command -v k3s >/dev/null 2>&1; then
  ARCHIVE="$(mktemp --suffix=.tar)"
  podman save --format docker-archive -o "${ARCHIVE}" \
    pixhawk-companion/camera-publisher:latest \
    pixhawk-companion/overlay:latest
  sudo k3s ctr images import "${ARCHIVE}"
  rm -f "${ARCHIVE}"
  echo "Images importées dans le containerd de K3s."
else
  echo "k3s introuvable : images construites avec Podman, import K3s ignoré."
fi
