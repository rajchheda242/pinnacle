#!/usr/bin/env bash
# Run on the Pi from ~/traffic_light: makes car_drive.py start on every boot.
#   bash install_service.sh           install + enable + start now
#   bash install_service.sh --remove  stop and remove it
set -euo pipefail
cd "$(dirname "$0")"
if [ "${1:-}" = "--remove" ]; then
  sudo systemctl disable --now pinnacle-car || true
  sudo rm -f /etc/systemd/system/pinnacle-car.service
  sudo systemctl daemon-reload
  echo "Removed."; exit 0
fi
# The webcam viewer would hold the camera; stop it.
sudo systemctl stop webcam-view 2>/dev/null || true
sudo cp pinnacle-car.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now pinnacle-car
sleep 4
systemctl --no-pager status pinnacle-car | head -5
journalctl -u pinnacle-car -n 10 --no-pager -o cat
echo
echo "Logs:   journalctl -u pinnacle-car -f"
echo "Stop:   sudo systemctl stop pinnacle-car     (until next boot)"
echo "Off:    sudo systemctl disable --now pinnacle-car"
echo "View:   http://$(hostname -I | awk '{print $1}'):8080"
