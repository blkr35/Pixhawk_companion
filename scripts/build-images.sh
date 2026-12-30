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
  echo "Images imported into the K3s containerd."
else
  echo "k3s not found: images built with Podman, K3s import skipped."
fi
