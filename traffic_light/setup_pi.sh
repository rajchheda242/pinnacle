#!/usr/bin/env bash
# Set up traffic light detection on the Pi 4. Run on the Pi from this folder:
#   bash setup_pi.sh
# Works offline: the Python packages are in wheels/. It creates ./venv that
# can also see the system picamera2 and numpy.
set -euo pipefail
cd "$(dirname "$0")"

arch=$(uname -m)
if [ "$arch" != "aarch64" ]; then
  echo "This Pi is running a 32-bit OS ($arch). onnxruntime needs 64-bit Raspberry Pi OS."
  echo "Re-flash with 'Raspberry Pi OS (64-bit)' in Raspberry Pi Imager, then run this again."
  exit 1
fi

py=$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')
echo "Python $py on $(. /etc/os-release; echo "$PRETTY_NAME")"
case "$py" in
  3.11|3.13) ;;
  *) echo "No bundled onnxruntime wheel for Python $py; will need internet for pip." ;;
esac

# picamera2 and numpy come from apt (preinstalled on most Pi OS images).
if ! python3 -c "import picamera2" 2>/dev/null; then
  echo "picamera2 missing; installing from apt (needs internet)..."
  sudo apt-get update && sudo apt-get install -y python3-picamera2 || \
    echo "Could not install picamera2. A USB webcam will still work (--source 0)."
fi
python3 -c "import numpy" 2>/dev/null || sudo apt-get install -y python3-numpy

if [ ! -d venv ]; then
  python3 -m venv --system-site-packages venv
fi
# --no-deps for onnxruntime/opencv so pip keeps the system numpy that picamera2 needs.
./venv/bin/pip install --no-index --find-links wheels --no-deps \
  flatbuffers packaging protobuf "onnxruntime==1.32.0" "opencv-python-headless==4.10.0.84" \
  || ./venv/bin/pip install --no-deps flatbuffers packaging protobuf onnxruntime "opencv-python-headless==4.10.0.84"

./venv/bin/python - <<'EOF'
import numpy, cv2, onnxruntime
print(f"numpy {numpy.__version__}  opencv {cv2.__version__}  onnxruntime {onnxruntime.__version__}")
try:
    import picamera2  # noqa: F401
    print("picamera2 OK")
except Exception as e:
    print(f"picamera2 not usable ({e}); use a USB webcam with --source 0")
EOF

echo
echo "Running self-tests..."
./venv/bin/python test_state.py | tail -1
./venv/bin/python test_images.py samples --out annotated | tail -3
echo
echo "Done. Next:"
echo "  ./venv/bin/python bench_models.py          # speed of each model on this Pi"
echo "  ./venv/bin/python tl_camera.py --stream    # live, view at http://$(hostname -I | awk '{print $1}'):8080"
