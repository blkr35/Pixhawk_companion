# Pixhawk_companion

Companion computer pour drone basé sur Raspberry Pi 4 / Raspberry Pi OS.

- Capture vidéo depuis une caméra USB UVC (Innomaker IMX662)
- Streaming RTSP via MediaMTX
- Overlays / traitement d'image OpenCV avec informations de vol (Pixhawk 2.4.8 via MAVLink)
- Orchestration K3s, images construites et exécutables avec Podman

## Démarrage rapide

```bash
sudo ./scripts/prepare-raspberry-pi-os.sh   # UART Pixhawk (puis reboot)
./scripts/install-k3s.sh                    # dépendances + K3s
./scripts/build-images.sh                   # images Podman (ARM64)
./scripts/deploy.sh                         # déploiement (ou --podman)
```

Flux obtenus :

- `rtsp://<ip-du-pi>:8554/live` — vidéo brute
- `rtsp://<ip-du-pi>:8554/live_overlay` — vidéo avec informations de vol incrustées

## Documentation

- [Architecture](docs/architecture.md)
- [Installation et configuration sur Raspberry Pi OS](docs/installation.md)
