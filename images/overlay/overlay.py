import os
import subprocess
import threading
import time

import cv2
import numpy as np
from pymavlink import mavutil

RTSP_URL = os.getenv("RTSP_URL", "rtsp://127.0.0.1:8554/live")
RTMP_OUT = os.getenv("RTMP_OUT", "rtmp://127.0.0.1:1935/live_overlay")
MAVLINK_DEVICE = os.getenv("MAVLINK_DEVICE", "/dev/ttyAMA0")
MAVLINK_BAUD = int(os.getenv("MAVLINK_BAUD", "57600"))
WIDTH = int(os.getenv("WIDTH", "1280"))
HEIGHT = int(os.getenv("HEIGHT", "720"))
FPS = int(os.getenv("FPS", "30"))
BITRATE = os.getenv("BITRATE", "2000k")

ARDUCOPTER_MODES = {
    0: "STABILIZE",
    1: "ACRO",
    2: "ALT_HOLD",
    3: "AUTO",
    4: "GUIDED",
    5: "LOITER",
    6: "RTL",
    7: "CIRCLE",
    9: "LAND",
    11: "DRIFT",
    13: "SPORT",
    14: "FLIP",
    15: "AUTOTUNE",
    16: "POSHOLD",
    17: "BRAKE",
    18: "THROW",
    19: "GUIDED_NOGPS",
    20: "SMART_RTL",
    21: "FLOWHOLD",
    22: "FOLLOW",
    23: "ZIGZAG",
    24: "SYSTEMID",
    25: "AUTOROTATE",
}

state = {
    "mode": "UNKNOWN",
    "armed": False,
    "lat": 0.0,
    "lon": 0.0,
    "alt": 0.0,
    "rel_alt": 0.0,
    "speed": 0.0,
    "heading": 0.0,
    "battery": -1,
    "voltage": 0.0,
    "fix": 0,
    "sats": 0,
}
lock = threading.Lock()


def mavlink_loop():
    while True:
        try:
            master = mavutil.mavlink_connection(
                MAVLINK_DEVICE, baud=MAVLINK_BAUD, dialect="ardupilot"
            )
            while True:
                msg = master.recv_match(blocking=True, timeout=30)
                if msg is None:
                    continue
                kind = msg.get_type()
                with lock:
                    if kind == "HEARTBEAT":
                        armed_flag = mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED
                        state["armed"] = bool(msg.base_mode & armed_flag)
                        state["mode"] = ARDUCOPTER_MODES.get(
                            msg.custom_mode, str(msg.custom_mode)
                        )
                    elif kind == "GLOBAL_POSITION_INT":
                        state["lat"] = msg.lat / 1e7
                        state["lon"] = msg.lon / 1e7
                        state["alt"] = msg.alt / 1000.0
                        state["rel_alt"] = msg.relative_alt / 1000.0
                        if msg.hdg != 65535:
                            state["heading"] = msg.hdg / 100.0
                    elif kind == "VFR_HUD":
                        state["speed"] = msg.groundspeed
                    elif kind == "SYS_STATUS":
                        state["battery"] = msg.battery_remaining
                        state["voltage"] = msg.voltage_battery / 1000.0
                    elif kind == "GPS_RAW_INT":
                        state["fix"] = msg.fix_type
                        state["sats"] = msg.satellites_visible
        except Exception as exc:
            print(f"mavlink: {exc}", flush=True)
            time.sleep(5)


def read_exact(stream, size):
    chunks = []
    remaining = size
    while remaining > 0:
        chunk = stream.read(remaining)
        if not chunk:
            return None
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


def draw_overlay(frame, snapshot):
    lines = [
        f"MODE {snapshot['mode']} | {'ARMED' if snapshot['armed'] else 'DISARMED'}",
        f"ALT {snapshot['alt']:.1f} m | REL {snapshot['rel_alt']:.1f} m",
        f"SPD {snapshot['speed']:.1f} m/s | HDG {snapshot['heading']:.0f} deg",
        f"BAT {snapshot['battery']} % | {snapshot['voltage']:.1f} V",
        f"GPS fix {snapshot['fix']} | sats {snapshot['sats']}",
        f"LAT {snapshot['lat']:.6f} | LON {snapshot['lon']:.6f}",
    ]
    for index, text in enumerate(lines):
        position = (12, 32 + index * 30)
        cv2.putText(
            frame, text, position, cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 4,
            cv2.LINE_AA,
        )
        cv2.putText(
            frame, text, position, cv2.FONT_HERSHEY_SIMPLEX, 0.7,
            (0, 255, 255), 2, cv2.LINE_AA,
        )
    cv2.drawMarker(
        frame, (WIDTH // 2, HEIGHT // 2), (0, 255, 0), cv2.MARKER_CROSS, 24, 2
    )
    if snapshot["armed"]:
        cv2.rectangle(frame, (0, 0), (WIDTH - 1, HEIGHT - 1), (0, 0, 255), 4)


def video_loop():
    while True:
        decoder = None
        encoder = None
        try:
            decoder = subprocess.Popen(
                [
                    "ffmpeg", "-hide_banner", "-loglevel", "error",
                    "-rtsp_transport", "tcp", "-i", RTSP_URL,
                    "-f", "rawvideo", "-pix_fmt", "bgr24", "-",
                ],
                stdout=subprocess.PIPE,
            )
            encoder = subprocess.Popen(
                [
                    "ffmpeg", "-hide_banner", "-loglevel", "error",
                    "-f", "rawvideo", "-pix_fmt", "bgr24",
                    "-s", f"{WIDTH}x{HEIGHT}", "-r", str(FPS), "-i", "-",
                    "-an", "-c:v", "libx264", "-preset", "veryfast",
                    "-tune", "zerolatency", "-b:v", BITRATE,
                    "-pix_fmt", "yuv420p", "-f", "flv", RTMP_OUT,
                ],
                stdin=subprocess.PIPE,
            )
            frame_size = WIDTH * HEIGHT * 3
            while True:
                raw = read_exact(decoder.stdout, frame_size)
                if raw is None:
                    break
                frame = np.frombuffer(raw, dtype=np.uint8).reshape(
                    (HEIGHT, WIDTH, 3)
                )
                with lock:
                    snapshot = dict(state)
                draw_overlay(frame, snapshot)
                encoder.stdin.write(frame.tobytes())
        except (BrokenPipeError, OSError) as exc:
            print(f"video: {exc}", flush=True)
        finally:
            for process in (decoder, encoder):
                if process is not None and process.poll() is None:
                    process.kill()
        time.sleep(3)


def main():
    threading.Thread(target=mavlink_loop, daemon=True).start()
    video_loop()


if __name__ == "__main__":
    main()
