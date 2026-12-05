"""Launch an extracted package and close it normally. No capture is started."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import win32con
import win32gui
import win32process

directory = Path(sys.argv[1]).resolve()
window = 0
# Keep the developer interpreter out of the installed app's lookup path.
environment = {key: value for key, value in os.environ.items()
               if key.upper() not in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV")}
environment["PATH"] = str(Path(os.environ["SystemRoot"]) / "System32")
process = subprocess.Popen([str(directory / "PersonalCam.exe")], cwd=directory, env=environment)


def observe(hwnd, found):
    if win32process.GetWindowThreadProcessId(hwnd)[1] == process.pid:
        title = win32gui.GetWindowText(hwnd)
        if title == "Personal Cam":
            found.append(hwnd)
    return True


try:
    for _ in range(120):
        windows = []
        win32gui.EnumWindows(observe, windows)
        if windows and win32gui.IsWindowVisible(windows[0]):
            window = windows[0]
            break
        if process.poll() is not None:
            raise RuntimeError(f"Packaged desktop terminated with {process.returncode}")
        time.sleep(.1)
    if not window:
        raise RuntimeError("Packaged desktop did not open")
    time.sleep(.4)
    helper = subprocess.run([str(directory / "PersonalCamCapture.exe"), "list"],
                            capture_output=True, cwd=directory, env=environment, timeout=15,
                            creationflags=subprocess.CREATE_NO_WINDOW, check=True)
    found = json.loads(helper.stdout)
    assert set(found) == {"audio", "video"}
    win32gui.PostMessage(window, win32con.WM_CLOSE, 0, 0)
    if process.wait(timeout=10):
        raise RuntimeError("Packaged desktop did not close normally")
    print("Packaged desktop opened and closed normally with a clean PATH.")
    print("The packaged DirectShow helper enumerated device classes without starting capture.")
finally:
    if process.poll() is None:
        process.terminate()
        process.wait(timeout=10)
