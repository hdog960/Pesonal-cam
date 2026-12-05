"""Launch the narrowly scoped firewall setup under Windows UAC."""
import asyncio
import subprocess
import sys
from ipaddress import IPv4Address, IPv4Network
from pathlib import Path

import pythoncom
import win32event
import win32process
from win32com.shell import shell, shellcon

from personal_cam.network import POWERSHELL


async def configure(lan):
    if not getattr(sys, "frozen", False):
        raise ValueError("Firewall setup is available from the packaged Personal Cam app.")
    address, subnet = IPv4Address(lan.address), IPv4Network(lan.subnet)
    if address not in subnet:
        raise ValueError("The selected network is invalid.")
    directory = Path(sys.executable).parent
    script = directory / "Firewall.ps1"
    params = subprocess.list2cmdline([
        "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned",
        "-File", str(script), "-Address", str(address), "-Subnet", str(subnet),
        "-InterfaceIndex", str(lan.index),
    ])
    pythoncom.CoInitialize()
    try:
        try:
            result = shell.ShellExecuteEx(
                fMask=shellcon.SEE_MASK_NOCLOSEPROCESS, lpVerb="runas", lpFile=POWERSHELL,
                lpParameters=params, nShow=0,
            )
        except Exception as error:
            raise ValueError("Firewall setup was cancelled or could not start.") from error
    finally:
        pythoncom.CoUninitialize()
    process = result["hProcess"]
    try:
        while win32event.WaitForSingleObject(process, 0) == win32event.WAIT_TIMEOUT:
            await asyncio.sleep(.2)
        if win32process.GetExitCodeProcess(process):
            raise ValueError("Firewall setup failed. Check that the Windows network is Private.")
    finally:
        process.Close()
