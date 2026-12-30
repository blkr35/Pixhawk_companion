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

FONT = cv2.FONT_HERSHEY_SIMPLEX
THICKNESS = 2
MARGIN = 12

PX4_MAIN_MODES = {
    1: "MANUAL",
    2: "ALTCTL",
    3: "POSCTL",
    4: "AUTO",
    5: "ACRO",
    6: "OFFBOARD",
    7: "STABILIZED",
    8: "RATTITUDE",
    10: "TERMINATION",
    11: "ALTITUDE_CRUISE",
    12: "MANUAL_PARKING",
}

PX4_AUTO_SUB_MODES = {
    1: "READY",
    2: "TAKEOFF",
    3: "LOITER",
    4: "MISSION",
    5: "RTL",
    6: "LAND",
    8: "FOLLOW_TARGET",
    9: "PRECLAND",
    10: "VTOL_TAKEOFF",
    19: "GUIDED_COURSE",
    20: "DESCEND",
}

PX4_POSCTL_SUB_MODES = {
    1: "ORBIT",
    2: "SLOW",
}

state = {
    "mode": "UNKNOWN",
    "armed": False,
    "alt": 0.0,
    "vs": 0.0,
    "speed": 0.0,
    "battery": -1,
}
lock = threading.Lock()


def px4_mode_label(custom_mode):
    main_mode = (custom_mode >> 16) & 0xFF
    sub_mode = (custom_mode >> 24) & 0xFF
    label = PX4_MAIN_MODES.get(main_mode, f"MAIN_{main_mode}")
    if main_mode == 4:
        sub_label = PX4_AUTO_SUB_MODES.get(sub_mode)
        if sub_label:
            return f"AUTO:{sub_label}"
    elif main_mode == 3:
        sub_label = PX4_POSCTL_SUB_MODES.get(sub_mode)
        if sub_label:
            return f"POSCTL:{sub_label}"
    return label


def mavlink_loop():
    while True:
        try:
            master = mavutil.mavlink_connection(
                MAVLINK_DEVICE, baud=MAVLINK_BAUD, dialect="common"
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
                        state["mode"] = px4_mode_label(msg.custom_mode)
                    elif kind == "GLOBAL_POSITION_INT":
                        state["alt"] = msg.relative_alt / 1000.0
                        state["vs"] = msg.vz / 100.0
                    elif kind == "VFR_HUD":
                        state["speed"] = msg.groundspeed
                    elif kind == "SYS_STATUS":
                        state["battery"] = msg.battery_remaining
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


def text_width(text, scale=1.0):
    (width, _), _ = cv2.getTextSize(text, FONT, scale, THICKNESS)
    return width


def draw_text(frame, text, x, y, scale=1.0, color=(0, 255, 255)):
    cv2.putText(
        frame, text, (x, y), FONT, scale, (0, 0, 0), THICKNESS + 3, cv2.LINE_AA
    )
    cv2.putText(frame, text, (x, y), FONT, scale, color, THICKNESS, cv2.LINE_AA)


def draw_text_right(frame, text, right_x, y):
    draw_text(frame, text, right_x - text_width(text), y)


def draw_text_center(frame, text, center_x, y, scale=1.0, color=(0, 255, 255)):
    draw_text(
        frame, text, center_x - text_width(text, scale) // 2, y, scale, color
    )


def draw_overlay(frame, snapshot):
    battery = snapshot["battery"]
    battery_text = f"{battery} %" if battery >= 0 else "-- %"
    draw_text(frame, f"ALT {snapshot['alt']:.1f} m", MARGIN, MARGIN + 30)
    draw_text_right(frame, f"BAT {battery_text}", WIDTH - MARGIN, MARGIN + 30)
    draw_text_center(frame, snapshot["mode"], WIDTH // 2, MARGIN + 30)
    draw_text(frame, f"AS {snapshot['vs']:.1f} m/s", MARGIN, HEIGHT - MARGIN)
    draw_text_right(
        frame, f"GS {snapshot['speed']:.1f} m/s", WIDTH - MARGIN, HEIGHT - MARGIN
    )
    if not snapshot["armed"]:
        draw_text_center(
            frame, "DISARMED", WIDTH // 2, HEIGHT // 2,
            scale=2.0, color=(0, 0, 255),
        )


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
