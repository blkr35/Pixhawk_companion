# Pixhawk_companion

Companion computer for a drone based on Raspberry Pi 4 / Raspberry Pi OS.

- Video capture from a USB UVC camera (Innomaker IMX662)
- RTSP streaming via MediaMTX
- Overlays / OpenCV image processing with flight information (Pixhawk 2.4.8 via MAVLink)
- K3s orchestration, images built and runnable with Podman

## Quick start

```bash
sudo ./scripts/prepare-raspberry-pi-os.sh   # Pixhawk UART (then reboot)
./scripts/install-k3s.sh                    # dependencies + K3s
./scripts/build-images.sh                   # Podman images (ARM64)
./scripts/deploy.sh                         # deployment (or --podman)
```

Resulting streams:

- `rtsp://<pi-ip>:8554/live` — raw video
- `rtsp://<pi-ip>:8554/live_overlay` — video with flight information overlays

## Documentation

- [Architecture](docs/architecture.md)
- [Installation and configuration on Raspberry Pi OS](docs/installation.md)
