# Architecture

## Vue d'ensemble

```
┌────────────────────── Raspberry Pi 4 (Raspberry Pi OS 64 bits) ──────────────────────┐
│                                                                                       │
│  Caméra USB UVC (IMX662)          Pixhawk 2.4.8 (UART GPIO14/15, MAVLink)            │
│        │ /dev/video0                            │ /dev/serial0 → ttyAMA0/ttyS0       │
│        ▼                                        ▼                                     │
│  ┌─────────────────┐   RTMP   ┌────────────┐   RTSP   ┌──────────────────────────┐   │
│  │ camera-publisher│ ───────▶ │ MediaMTX   │ ───────▶ │ overlay                  │   │
│  │ (ffmpeg, V4L2)  │  :1935   │ (:8554 RTSP│          │ OpenCV + pymavlink       │   │
│  │                 │          │  :1935 RTMP)│          │  décodage RTSP           │   │
│  └─────────────────┘          └────────────┘          │  fusion MAVLink          │   │
│                                     │                 │  encodage H.264          │   │
│                                     │ RTMP :1935      └──────────────────────────┘   │
│                                     └──────────────▶ flux live_overlay                │
│                                                                                       │
│  Sorties : rtsp://<ip-pi>:8554/live (brut) · rtsp://<ip-pi>:8554/live_overlay         │
│            http://<ip-pi>:8888/live_overlay (HLS)                                     │
└───────────────────────────────────────────────────────────────────────────────────────┘
```

## Rôles des composants

| Composant | Image | Rôle |
|---|---|---|
| `mediamtx` | `bluenviron/mediamtx:latest` | Serveur RTSP/RTMP/HLS. La configuration par défaut accepte de publier n'importe quel chemin (`live`, `live_overlay`). |
| `camera-publisher` | `pixhawk-companion/camera-publisher` (build Podman) | Capture la caméra UVC via V4L2 (`/dev/video0`), encode en H.264 (libx264) et publie vers MediaMTX en RTMP sur le chemin `live`. |
| `overlay` | `pixhawk-companion/overlay` (build Podman) | Lit le flux RTSP `live`, lit le MAVLink du Pixhawk sur l'UART, dessine les informations de vol avec OpenCV, ré-encode et republie sur `live_overlay`. |

## Choix techniques

- **K3s + Podman** : K3s utilise nativement containerd comme runtime (Podman n'expose pas de CRI). Podman intervene à deux niveaux :
  1. construction des images OCI ARM64 (`podman build`, script `build-images.sh`), importées ensuite dans containerd via `k3s ctr images import` ;
  2. exécution alternative des mêmes manifests sans K3s via `podman play kube` (`deploy.sh --podman`).
- **hostNetwork** : les trois workloads partagent le réseau de la machine. Les flux locaux transitent en `127.0.0.1` (RTMP :1935, RTSP :8554), ce qui simplifie le déploiement et rend les manifests compatibles avec `podman play kube` (pas de Service ni de DNS Kubernetes requis). Les flux sont exposés externally via les ports de la machine.
- **Pods privilégiés + hostPath** : l'accès aux périphériques `/dev/video0` et à l'UART du Pixhawk nécessite les devices de l'hôte. Les manifests montent le device exact dans le pod et utilisent `privileged: true`. Acceptable pour un companion embarqué dédié ; à durcir si le cluster héberge d'autres charges.
- **Pas de ConfigMap ni de Service** : volontairement, pour rester compatible `podman play kube`.

## Télémetrie MAVLink

Le pod `overlay` ouvre l'UART du Pixhawk directement avec `pymavlink` (dialecte ArduPilot, compatible messages common). Messages exploités :

- `HEARTBEAT` : mode de vol, armé/désarmé
- `GLOBAL_POSITION_INT` : latitude, longitude, altitude, altitude relative, cap
- `VFR_HUD` : vitesse sol
- `SYS_STATUS` : battery restante, tension
- `GPS_RAW_INT` : fix GPS, satellites visibles

Le mapping des modes de vol fourni est celui d'**ArduCopter**. Pour PX4, adapter `ARDUCOPTER_MODES` dans `images/overlay/overlay.py` (les `custom_mode` de HEARTBEAT suivent la numérotation PX4).

## Variables d'environnement

| Pod | Variable | Défaut | Description |
|---|---|---|---|
| camera-publisher | `CAMERA_DEVICE` | `/dev/video0` (résolu par deploy.sh) | Device V4L2 |
| camera-publisher | `RTMP_URL` | `rtmp://127.0.0.1:1935/live` | Publication MediaMTX |
| camera-publisher | `WIDTH`/`HEIGHT`/`FPS`/`BITRATE` | `1280`/`720`/`30`/`2000k` | Format d'encodage |
| overlay | `MAVLINK_DEVICE` | `/dev/serial0` résolu | Device UART |
| overlay | `MAVLINK_BAUD` | `57600` | Baudrate télémétrie Pixhawk |
| overlay | `RTSP_URL` | `rtsp://127.0.0.1:8554/live` | Flux source |
| overlay | `RTMP_OUT` | `rtmp://127.0.0.1:1935/live_overlay` | Flux overlay |
| overlay | `WIDTH`/`HEIGHT`/`FPS`/`BITRATE` | idem publisher | Doivent correspondre au flux source |
