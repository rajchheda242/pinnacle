#!/bin/bash
# Show the USB webcam full screen on the Pi's HDMI monitor.
# Draws directly to the display (SDL kmsdrm), no compositor needed.
# Usage: ./webcam_view.sh [device] [size]     e.g. ./webcam_view.sh /dev/video0 1280x720
# Stop:  sudo systemctl stop webcam-view
DEV=${1:-/dev/video0}
SIZE=${2:-1280x720}
sudo systemctl kill -s KILL webcam-view 2>/dev/null
sudo systemctl stop webcam-view 2>/dev/null
sudo systemctl reset-failed webcam-view 2>/dev/null
sudo systemd-run --unit=webcam-view \
  -p User=pi -p PAMName=login -p TTYPath=/dev/tty1 -p TTYReset=yes -p TTYVHangup=yes \
  -p StandardInput=tty-fail -p StandardOutput=journal -p StandardError=journal \
  -p UtmpIdentifier=tty1 -p UtmpMode=user \
  -p Conflicts=getty@tty1.service -p After=getty@tty1.service \
  -p Restart=on-failure -p RestartSec=3 \
  -E SDL_VIDEODRIVER=kmsdrm -E SDL_AUDIODRIVER=dummy \
  /usr/bin/ffplay -hide_banner -loglevel warning -an \
     -fflags nobuffer -flags low_delay -framedrop \
     -f v4l2 -input_format mjpeg -video_size "$SIZE" -framerate 30 -fs "$DEV"
sleep 4
if systemctl is-active --quiet webcam-view; then
  echo "Webcam feed is on the screen."
else
  journalctl -u webcam-view -n 10 --no-pager -o cat
fi
