# Installation sur Raspberry Pi OS

Guide complet pour installer la stack sur un Raspberry Pi 4 sous Raspberry Pi OS (64 bits recommandé, Bookworm ou plus récent).

## Prérequis matériel et câblage

- Raspberry Pi 4, caméra Innomaker USB UVC (IMX662) branchée en USB.
- Pixhawk 2.4.8 relié à l'UART du Pi :
  - TX du Pixhawk → RX du Pi (GPIO15, pin 10)
  - RX du Pixhawk → TX du Pi (GPIO14, pin 8)
  - GND du Pixhawk → GND du Pi (pin 6 ou 9)
  - Les niveaux sont en 3,3 V sur le Pi : ne pas relier directement du 5 V.

## 1. Préparer Raspberry Pi OS (UART série)

L'UART doit être activée et la console série désactivée pour laisser la place au MAVLink :

```bash
sudo ./scripts/prepare-raspberry-pi-os.sh
sudo reboot
```

Le script sauvegarde `config.txt` et `cmdline.txt` (suffixe `.bak`), active `enable_uart=1`, retire la console série et désactive les getty série.

Après redémarrage, vérifiez les devices :

```bash
readlink -f /dev/serial0    # device UART réel (ttyAMA0 ou ttyS0 selon le mapping Bluetooth)
ls -l /dev/video0           # caméra UVC
```

Si `/dev/serial0` n'existe pas, vérifiez le câblage et le `config.txt`. Notez le résultat de `readlink` : `deploy.sh` l'utilisera automatiquement, ou vous pouvez forcer avec la variable `SERIAL_DEVICE`.

## 2. Installer les dépendances et K3s

```bash
sudo apt-get update
sudo apt-get install -y podman curl ffmpeg
./scripts/install-k3s.sh
```

Vérification :

```bash
sudo k3s kubectl get nodes
```

## 3. Construire les images avec Podman

```bash
./scripts/build-images.sh
```

Le script construit les images ARM64 `pixhawk-companion/camera-publisher` et `pixhawk-companion/overlay`, puis les importe dans le containerd de K3s. Sans K3s installé, les images restent simplement disponibles localement pour `podman play kube`.

## 4. Déployer la stack

Avec K3s (runtime principal) :

```bash
./scripts/deploy.sh
```

Ou sans K3s, directement avec Podman :

```bash
./scripts/deploy.sh --podman
```

`deploy.sh` résout les devices réels (`/dev/video0`, `/dev/serial0`), remplace les placeholders `__VIDEO_DEVICE__` et `__SERIAL_DEVICE__` des manifests, puis applique le tout. Variables forçables : `VIDEO_DEVICE`, `SERIAL_DEVICE`.

Suivi des pods K3s :

```bash
sudo k3s kubectl -n drone get pods -w
```

## 5. Tester les flux

En local sur le Pi :

```bash
ffplay -rtsp_transport tcp rtsp://127.0.0.1:8554/live           # vidéo brute
ffplay -rtsp_transport tcp rtsp://127.0.0.1:8554/live_overlay   # vidéo avec overlays
```

Depuis un autre poste (VLC, ffplay, ou lecteur RTSP) :

```
rtsp://<ip-du-pi>:8554/live_overlay
```

Un rendu HLS est aussi disponible sur `http://<ip-du-pi>:8888/live_overlay`.

## 6. Réglages courants

- **Résolution / fps / bitrate** : variables `WIDTH`, `HEIGHT`, `FPS`, `BITRATE` dans `k8s/20-camera-publisher.yaml` et `k8s/30-overlay.yaml` (les deux pods doivent utiliser le même format). La caméra USB 2.0 limite le débit : 1280x720 à 30 fps est un point de départ sûr.
- **Format caméra** : si ffmpeg se plaint du format V4L2, ajouter `-input_format mjpeg` (ou `yuyv422`) dans `images/camera-publisher/publish.sh` selon les capacités de la caméra (`v4l2-ctl --list-formats-ext -d /dev/video0`).
- **Baudrate MAVLink** : variable `MAVLINK_BAUD` dans `k8s/30-overlay.yaml`. `57600` est le défaut ArduPilot ; essayez `115200` si la télémétrie est illisible (paramètre du Pixhawk, ex. `SERIAL2_BAUD` sous ArduPilot).
- **Modes de vol PX4** : adapter le dictionnaire `ARDUCOPTER_MODES` dans `images/overlay/overlay.py`, puis reconstruire les images.

## Dépannage

- **ImagePullBackOff sur les images `pixhawk-companion/*`** : relancer `./scripts/build-images.sh` pour réimporter les images dans K3s.
- **La caméra est occupée** : un seul processus peut streamer `/dev/video0`. Vérifiez qu'aucun autre programme (mode UI de la caméra, autre instance du publisher) ne la monopolise.
- **Device introuvable dans le pod** : après un redémarrage, le device peut changer (`/dev/video1`). Relancez `deploy.sh` ou utilisez un chemin stable `/dev/v4l/by-id/...` via `VIDEO_DEVICE`.
- **Overlays à zéro / mode UNKNOWN** : baudrate incorrect ou TX/RX inversés ; vérifier avec `sudo cat /dev/serial0` (des trames MAVLink binaires doivent défiler lorsque le Pixhawk est allumé).
- **`podman play kube`** : alternative simplifiée, sans namespace ni Service. K3s reste le runtime de référence pour la supervision (redémarrage auto, rollback).

## Sécurité

Les pods `camera-publisher` et `overlay` sont `privileged` et montent des devices de l'hôte. Réservez ce cluster à cet usage companion ; ne pas y déployer de charges tierces sans durcissement (runtime non privilégié, devices ciblés via cgroup).
