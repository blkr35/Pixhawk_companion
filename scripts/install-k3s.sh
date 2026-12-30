#!/usr/bin/env bash
set -euo pipefail

for cmd in podman curl; do
  if ! command -v "${cmd}" >/dev/null 2>&1; then
    echo "Installing ${cmd}..."
    sudo apt-get update
    sudo apt-get install -y "${cmd}"
  fi
done

if ! command -v k3s >/dev/null 2>&1; then
  curl -sfL https://get.k3s.io | sudo sh -s - --write-kubeconfig-mode 644
fi

sudo k3s kubectl get nodes
echo "K3s kubeconfig: /etc/rancher/k3s/k3s.yaml"
