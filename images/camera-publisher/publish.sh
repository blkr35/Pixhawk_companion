#!/bin/sh
set -eu

CAMERA_DEVICE="${CAMERA_DEVICE:-/dev/video0}"
RTMP_URL="${RTMP_URL:-rtmp://127.0.0.1:1935/live}"
WIDTH="${WIDTH:-1280}"
HEIGHT="${HEIGHT:-720}"
FPS="${FPS:-30}"
BITRATE="${BITRATE:-2000k}"

exec ffmpeg -hide_banner -loglevel warning \
  -f v4l2 \
  -video_size "${WIDTH}x${HEIGHT}" \
  -framerate "${FPS}" \
  -i "${CAMERA_DEVICE}" \
  -an \
  -c:v libx264 -preset veryfast -tune zerolatency \
  -b:v "${BITRATE}" -pix_fmt yuv420p -g 60 \
  -f flv "${RTMP_URL}"
