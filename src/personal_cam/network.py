"""Windows Private physical interfaces and their IPv4 subnet."""
import asyncio
import ctypes
import json
import os
import subprocess
from dataclasses import dataclass
from ipaddress import IPv4Address, IPv4Network
from pathlib import Path

HTTPS_PORT = 45180
RFC1918 = tuple(IPv4Network(net) for net in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))
POWERSHELL = str(Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe")
NETWORK_QUERY = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$private = @(Get-NetConnectionProfile | Where-Object NetworkCategory -eq Private)
$physical = @(Get-NetAdapter -Physical | Where-Object Status -eq Up)
$networks = @(foreach ($profile in $private) {
    if ($profile.InterfaceIndex -in $physical.ifIndex) {
        Get-NetIPAddress -InterfaceIndex $profile.InterfaceIndex -AddressFamily IPv4 |
            Where-Object { $_.AddressState -eq 'Preferred' -and -not $_.SkipAsSource } |
            Select-Object InterfaceIndex,InterfaceAlias,IPAddress,PrefixLength
    }
})
ConvertTo-Json -InputObject $networks -Compress
"""


@dataclass(frozen=True)
class Lan:
    index: int
    name: str
    address: str
    subnet: IPv4Network

    @property
    def origin(self):
        return f"https://{self.address}:{HTTPS_PORT}"

    def permits(self, address, *, allow_loopback=False):
        try:
            peer = IPv4Address(address)
        except (TypeError, ValueError):
            return False
        return (
            peer in self.subnet and (allow_loopback or not peer.is_loopback)
            and peer not in (self.subnet.network_address, self.subnet.broadcast_address)
        )


async def available_networks():
    process = await asyncio.create_subprocess_exec(
        POWERSHELL, "-NoProfile", "-NonInteractive", "-Command", NETWORK_QUERY,
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW,
    )
    try:
        stdout, _ = await asyncio.wait_for(process.communicate(), 8)
        if process.returncode:
            raise RuntimeError("Windows could not verify the selected network profile.")
        result = []
        for row in json.loads(stdout.decode("utf-8-sig")):
            network = IPv4Network(f"{row['IPAddress']}/{row['PrefixLength']}", strict=False)
            if any(network.subnet_of(private) for private in RFC1918) and network.prefixlen <= 30:
                result.append(Lan(row["InterfaceIndex"], row["InterfaceAlias"], row["IPAddress"], network))
        return result
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()


def suspended_milliseconds():
    kernel = ctypes.windll.kernel32
    kernel.GetTickCount64.restype = ctypes.c_ulonglong
    awake = ctypes.c_ulonglong()
    if not kernel.QueryUnbiasedInterruptTime(ctypes.byref(awake)):
        raise OSError("Windows power state unavailable")
    return kernel.GetTickCount64() - awake.value // 10000
