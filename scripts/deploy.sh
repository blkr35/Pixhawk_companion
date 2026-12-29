#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUNTIME="k3s"
if [[ "${1:-}" == "--podman" ]]; then
  RUNTIME="podman"
fi

VIDEO_DEVICE="${VIDEO_DEVICE:-$(readlink -f /dev/video0)}"
SERIAL_DEVICE="${SERIAL_DEVICE:-$(readlink -f /dev/serial0)}"

RENDERED="$(mktemp -d)"
for manifest in "${ROOT}"/k8s/*.yaml; do
  sed -e "s|__VIDEO_DEVICE__|${VIDEO_DEVICE}|g" \
      -e "s|__SERIAL_DEVICE__|${SERIAL_DEVICE}|g" \
      "${manifest}" > "${RENDERED}/$(basename "${manifest}")"
done

if [[ "${RUNTIME}" == "k3s" ]]; then
  sudo k3s kubectl apply -f "${RENDERED}"
  for deployment in mediamtx camera-publisher overlay; do
    sudo k3s kubectl -n drone rollout status "deployment/${deployment}" --timeout=180s
  done
else
  for manifest in "${RENDERED}"/1*.yaml "${RENDERED}"/2*.yaml "${RENDERED}"/3*.yaml; do
    sed -i '/^[[:space:]]*namespace: drone$/d' "${manifest}"
  done
  podman play kube "${RENDERED}/10-mediamtx.yaml" \
    "${RENDERED}/20-camera-publisher.yaml" \
    "${RENDERED}/30-overlay.yaml"
fi

echo "Flux RTSP brut       : rtsp://<ip-du-pi>:8554/live"
echo "Flux RTSP overlay    : rtsp://<ip-du-pi>:8554/live_overlay"
echo "Page HLS MediaMTX    : http://<ip-du-pi>:8888/live_overlay"
