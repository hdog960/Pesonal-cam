from pathlib import Path

from PyInstaller.utils.hooks import collect_delvewheel_libs_directory

root = Path(SPECPATH).parent
source = root / "src" / "personal_cam"
av_data, av_libraries = collect_delvewheel_libs_directory("av")

host = Analysis(
    [str(source / "desktop.py")], pathex=[str(root / "src")],
    binaries=av_libraries,
    datas=av_data + [(str(source / "viewer"), "personal_cam/viewer")],
    hiddenimports=["av.device", "win32timezone"],
)
capture = Analysis(
    [str(source / "capture_worker.py")], pathex=[str(root / "src")],
    binaries=av_libraries, datas=av_data, hiddenimports=["av.device"],
)
host_exe = EXE(
    PYZ(host.pure), host.scripts, [], name="PersonalCam", console=False,
    exclude_binaries=True, upx=False, icon=str(root / "scripts" / "icon.ico"),
)
worker_exe = EXE(
    PYZ(capture.pure), capture.scripts, [], name="PersonalCamCapture",
    console=True, exclude_binaries=True, upx=False, icon=str(root / "scripts" / "icon.ico"),
)
coll = COLLECT(
    host_exe, worker_exe, host.binaries + capture.binaries,
    host.datas + capture.datas, strip=False, upx=False, name="PersonalCam",
)
