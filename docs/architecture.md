# Architecture

## Overview

```
┌────────────────────── Raspberry Pi 4 (Raspberry Pi OS 64-bit) ──────────────────────┐
│                                                                                       │
│  USB UVC camera (IMX662)          Pixhawk 2.4.8 (UART GPIO14/15, MAVLink)            │
│        │ /dev/video0                            │ /dev/serial0 → ttyAMA0/ttyS0       │
│        ▼                                        ▼                                     │
│  ┌─────────────────┐   RTMP   ┌────────────┐   RTSP   ┌──────────────────────────┐   │
│  │ camera-publisher│ ───────▶ │ MediaMTX   │ ───────▶ │ overlay                  │   │
│  │ (ffmpeg, V4L2)  │  :1935   │ (:8554 RTSP│          │ OpenCV + pymavlink       │   │
│  │                 │          │  :1935 RTMP)│          │  RTSP decoding           │   │
│  └─────────────────┘          └────────────┘          │  MAVLink fusion          │   │
│                                     │                 │  H.264 re-encoding       │   │
│                                     │ RTMP :1935      └──────────────────────────┘   │
│                                     └──────────────▶ live_overlay stream              │
│                                                                                       │
│  Outputs: rtsp://<pi-ip>:8554/live (raw) · rtsp://<pi-ip>:8554/live_overlay           │
│           http://<pi-ip>:8888/live_overlay (HLS)                                      │
└───────────────────────────────────────────────────────────────────────────────────────┘
```

## Component roles

| Component | Image | Role |
|---|---|---|
| `mediamtx` | `bluenviron/mediamtx:latest` | RTSP/RTMP/HLS server. The default configuration accepts publishing to any path (`live`, `live_overlay`). |
| `camera-publisher` | `pixhawk-companion/camera-publisher` (Podman build) | Captures the UVC camera via V4L2 (`/dev/video0`), encodes H.264 (libx264) and publishes to MediaMTX over RTMP on path `live`. |
| `overlay` | `pixhawk-companion/overlay` (Podman build) | Reads the `live` RTSP stream, reads Pixhawk MAVLink on the UART, draws the flight overlay with OpenCV (ALT relative to takeoff top left, BAT % top right, flight mode top center, AS bottom left, GS bottom right, DISARMED message centered when not armed), re-encodes and republishes on `live_overlay`. |

## Technical choices

- **K3s + Podman**: K3s natively uses containerd as runtime (Podman does not expose a CRI). Podman acts at two levels:
  1. building ARM64 OCI images (`podman build`, `build-images.sh` script), then imported into containerd via `k3s ctr images import`;
  2. alternative execution of the same manifests without K3s via `podman play kube` (`deploy.sh --podman`).
- **hostNetwork**: the three workloads share the machine network. Local flows transit over `127.0.0.1` (RTMP :1935, RTSP :8554), which simplifies deployment and makes the manifests compatible with `podman play kube` (no Kubernetes Service or DNS required). Streams are exposed externally through the machine ports.
- **Privileged pods + hostPath**: accessing `/dev/video0` and the Pixhawk UART devices requires host devices. The manifests mount the exact device into the pod and use `privileged: true`. Acceptable for a dedicated embedded companion; to be hardened if the cluster hosts other workloads.
- **No ConfigMap or Service**: intentionally, to remain compatible with `podman play kube`.

## MAVLink telemetry

The `overlay` pod opens the Pixhawk UART directly with `pymavlink` (common dialect). Messages used:

- `HEARTBEAT`: flight mode (PX4 `custom_mode` decoded into a label: main mode plus AUTO/POSCTL sub-mode, displayed top center) and armed state (a `DISARMED` message is centered on screen while not armed)
- `GLOBAL_POSITION_INT`: altitude relative to takeoff (`relative_alt`, displayed top left as `ALT`) and vertical speed (`vz`, displayed bottom left as `AS`)
- `VFR_HUD`: ground speed in m/s, displayed bottom right as `GS`
- `SYS_STATUS`: remaining battery percentage, displayed top right as `BAT` (`-- %` until the first `SYS_STATUS` is received)

Notes: `ALT` is relative to takeoff. The `DISARMED` message is shown by default until the first `HEARTBEAT` is received. The mode mapping follows PX4 `px4_custom_mode.h` (`main_mode` = bits 16-23, `sub_mode` = bits 24-31 of `custom_mode`); for ArduCopter, replace it with the ArduCopter `custom_mode` table.

## Environment variables

| Pod | Variable | Default | Description |
|---|---|---|---|
| camera-publisher | `CAMERA_DEVICE` | `/dev/video0` (resolved by deploy.sh) | V4L2 device |
| camera-publisher | `RTMP_URL` | `rtmp://127.0.0.1:1935/live` | MediaMTX publication |
| camera-publisher | `WIDTH`/`HEIGHT`/`FPS`/`BITRATE` | `1280`/`720`/`30`/`2000k` | Encoding format |
| overlay | `MAVLINK_DEVICE` | `/dev/serial0` resolved | UART device |
| overlay | `MAVLINK_BAUD` | `57600` | Pixhawk telemetry baudrate |
| overlay | `RTSP_URL` | `rtsp://127.0.0.1:8554/live` | Source stream |
| overlay | `RTMP_OUT` | `rtmp://127.0.0.1:1935/live_overlay` | Overlay stream |
| overlay | `WIDTH`/`HEIGHT`/`FPS`/`BITRATE` | same as publisher | Must match the source stream |
