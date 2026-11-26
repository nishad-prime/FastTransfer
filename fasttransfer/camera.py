"""Optional webcam QR scanning (needs opencv-python + pyzbar)."""

from __future__ import annotations

import os
import threading
import time


def camera_available() -> tuple[bool, str]:
    try:
        import cv2  # noqa: F401
    except Exception:  # noqa: BLE001
        return False, "Webcam scanning needs opencv-python (pip install opencv-python)."
    try:
        from pyzbar.pyzbar import decode  # noqa: F401
    except Exception:  # noqa: BLE001
        return False, "Webcam scanning needs pyzbar (pip install pyzbar)."
    return True, ""


class CameraReader:
    """Reads frames on a background thread and reports the first QR it sees."""

    def __init__(self):
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._frame = None
        self._code: str | None = None
        self._error: str | None = None
        self._thread: threading.Thread | None = None

    def start(self):
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()

    def snapshot(self):
        with self._lock:
            return self._frame, self._code, self._error

    def _run(self):
        capture = None
        try:
            import cv2
            from PIL import Image
            from pyzbar.pyzbar import decode

            if os.name == "nt":
                capture = cv2.VideoCapture(0, cv2.CAP_DSHOW)
                if not capture.isOpened():
                    capture.release()
                    capture = cv2.VideoCapture(0)
            else:
                capture = cv2.VideoCapture(0)
            if not capture.isOpened():
                raise RuntimeError("No camera could be opened.")

            capture.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            capture.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            misses = 0
            while not self._stop.is_set():
                ok, frame = capture.read()
                if not ok:
                    misses += 1
                    if misses > 50:
                        raise RuntimeError("The camera stopped responding.")
                    time.sleep(0.05)
                    continue
                misses = 0
                found = None
                try:
                    for symbol in decode(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)):
                        try:
                            found = symbol.data.decode("utf-8")
                        except Exception:  # noqa: BLE001
                            continue
                        break
                except Exception:  # noqa: BLE001 - a bad frame should not stop the camera
                    found = None
                image = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
                with self._lock:
                    self._frame = image
                    if found and not self._code:
                        self._code = found
                if found:
                    break
        except Exception as exc:  # noqa: BLE001 - surfaced in the dialog
            with self._lock:
                self._error = str(exc) or exc.__class__.__name__
        finally:
            if capture is not None:
                try:
                    capture.release()
                except Exception:  # noqa: BLE001
                    pass
