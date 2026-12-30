# Installation on Raspberry Pi OS

Complete guide to installing the stack on a Raspberry Pi 4 running Raspberry Pi OS (64-bit recommended, Bookworm or newer).

## Hardware and wiring prerequisites

- Raspberry Pi 4, Innomaker USB UVC camera (IMX662) connected over USB.
- Pixhawk 2.4.8 wired to the Pi UART:
  - Pixhawk TX → Pi RX (GPIO15, pin 10)
  - Pixhawk RX → Pi TX (GPIO14, pin 8)
  - Pixhawk GND → Pi GND (pin 6 or 9)
  - Logic levels are 3.3 V on the Pi: do not wire 5 V directly.

## 1. Prepare Raspberry Pi OS (serial UART)

The UART must be enabled and the serial console disabled to leave room for MAVLink:

```bash
sudo ./scripts/prepare-raspberry-pi-os.sh
sudo reboot
```

The script backs up `config.txt` and `cmdline.txt` (`.bak` suffix), enables `enable_uart=1`, removes the serial console and disables serial getty.

After reboot, check the devices:

```bash
readlink -f /dev/serial0    # real UART device (ttyAMA0 or ttyS0 depending on Bluetooth mapping)
ls -l /dev/video0           # UVC camera
```

If `/dev/serial0` does not exist, check the wiring and `config.txt`. Note the `readlink` output: `deploy.sh` uses it automatically, or you can force it with the `SERIAL_DEVICE` variable.

## 2. Install dependencies and K3s

```bash
sudo apt-get update
sudo apt-get install -y podman curl ffmpeg
./scripts/install-k3s.sh
```

Check:

```bash
sudo k3s kubectl get nodes
```

## 3. Build images with Podman

```bash
./scripts/build-images.sh
```

The script builds the ARM64 images `pixhawk-companion/camera-publisher` and `pixhawk-companion/overlay`, then imports them into the K3s containerd. Without K3s installed, the images remain available locally for `podman play kube`.

## 4. Deploy the stack

With K3s (primary runtime):

```bash
./scripts/deploy.sh
```

Or without K3s, directly with Podman:

```bash
./scripts/deploy.sh --podman
```

`deploy.sh` resolves the real devices (`/dev/video0`, `/dev/serial0`), replaces the `__VIDEO_DEVICE__` and `__SERIAL_DEVICE__` placeholders in the manifests, then applies everything. Forceable variables: `VIDEO_DEVICE`, `SERIAL_DEVICE`.

Follow K3s pods:

```bash
sudo k3s kubectl -n drone get pods -w
```

## 5. Test the streams

Locally on the Pi:

```bash
ffplay -rtsp_transport tcp rtsp://127.0.0.1:8554/live           # raw video
ffplay -rtsp_transport tcp rtsp://127.0.0.1:8554/live_overlay   # video with overlays
```

From another machine (VLC, ffplay, or any RTSP player):

```
rtsp://<pi-ip>:8554/live_overlay
```

An HLS render is also available on `http://<pi-ip>:8888/live_overlay`.

## 6. Common settings

- **Resolution / fps / bitrate**: `WIDTH`, `HEIGHT`, `FPS`, `BITRATE` variables in `k8s/20-camera-publisher.yaml` and `k8s/30-overlay.yaml` (both pods must use the same format). The USB 2.0 camera limits bandwidth: 1280x720 at 30 fps is a safe starting point.
- **Camera format**: if ffmpeg complains about the V4L2 format, add `-input_format mjpeg` (or `yuyv422`) in `images/camera-publisher/publish.sh` depending on camera capabilities (`v4l2-ctl --list-formats-ext -d /dev/video0`).
- **MAVLink baudrate**: `MAVLINK_BAUD` variable in `k8s/30-overlay.yaml`. `57600` is the ArduPilot default; try `115200` if telemetry is unreadable (Pixhawk parameter, e.g. `SERIAL2_BAUD` on ArduPilot).

## Troubleshooting

- **ImagePullBackOff on `pixhawk-companion/*` images**: rerun `./scripts/build-images.sh` to reimport images into K3s.
- **Camera busy**: only one process can stream `/dev/video0`. Check that no other program (camera UI, another publisher instance) monopolizes it.
- **Device missing in the pod**: after a reboot, the device may change (`/dev/video1`). Rerun `deploy.sh` or use a stable `/dev/v4l/by-id/...` path via `VIDEO_DEVICE`.
- **Overlays stuck at zero**: wrong baudrate or TX/RX swapped; check with `sudo cat /dev/serial0` (binary MAVLink frames should scroll when the Pixhawk is powered on). If `ALT`/`AS` stay at zero while `GS` updates, the Pixhawk may not be sending `GLOBAL_POSITION_INT`.
- **Flight mode shows UNKNOWN**: no `HEARTBEAT` received (baudrate or wiring). The mapping covers PX4 by default; for ArduCopter, replace it with the ArduCopter `custom_mode` table in `images/overlay/overlay.py`.
- **`podman play kube`**: simplified alternative, without namespace or Service. K3s remains the reference runtime for supervision (auto-restart, rollback).

## Security

The `camera-publisher` and `overlay` pods are `privileged` and mount host devices. Reserve this cluster for this companion usage; do not deploy third-party workloads on it without hardening (non-privileged runtime, targeted devices via cgroup).
