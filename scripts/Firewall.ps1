[CmdletBinding()]
param(
    [string]$Address,
    [string]$Subnet,
    [int]$InterfaceIndex,
    [switch]$Remove
)
$ErrorActionPreference = 'Stop'
$exe = Join-Path $PSScriptRoot 'PersonalCam.exe'
$names = @('PersonalCam-HTTPS', 'PersonalCam-WebRTC')
function Remove-Rules {
    Get-NetFirewallRule -Name $names -ErrorAction SilentlyContinue | Remove-NetFirewallRule
}
if ($Remove) {
    Remove-Rules
    exit 0
}
if (!(Test-Path -LiteralPath $exe -PathType Leaf)) { throw 'PersonalCam.exe is missing' }
$private = Get-NetConnectionProfile -InterfaceIndex $InterfaceIndex
if ($private.NetworkCategory -ne 'Private') { throw 'Select a Private network first' }
$physical = Get-NetAdapter -Physical | Where-Object { $_.ifIndex -eq $InterfaceIndex -and $_.Status -eq 'Up' }
if (!$physical) { throw 'Select a connected physical adapter' }
$local = Get-NetIPAddress -InterfaceIndex $InterfaceIndex -AddressFamily IPv4 |
    Where-Object { $_.IPAddress -eq $Address -and $_.AddressState -eq 'Preferred' } |
    Select-Object -First 1
if (!$local) { throw 'The selected address is unavailable' }
$parts = $Subnet.Split('/')
$range = [System.Net.IPAddress]::Parse($parts[0]).GetAddressBytes()
$prefix = [int]$parts[1]
$bytes = [System.Net.IPAddress]::Parse($Address).GetAddressBytes()
if ($range.Length -ne 4 -or $bytes.Length -ne 4 -or $prefix -ne $local.PrefixLength -or $prefix -gt 30) {
    throw 'The selected subnet is invalid'
}
for ($i = 0; $i -lt 4; $i++) {
    $bits = [Math]::Max(0, [Math]::Min(8, $prefix - 8 * $i))
    $mask = 256 - [Math]::Pow(2, 8 - $bits)
    if (($bytes[$i] -band [int]$mask) -ne $range[$i]) { throw 'Subnet does not match the network' }
}
$restricted = ($range[0] -eq 10 -and $prefix -ge 8) -or
    ($range[0] -eq 172 -and $range[1] -ge 16 -and $range[1] -le 31 -and $prefix -ge 12) -or
    ($range[0] -eq 192 -and $range[1] -eq 168 -and $prefix -ge 16)
if (!$restricted) { throw 'The subnet is outside the supported home IPv4 ranges' }
$common = @{
    Program = $exe; Direction = 'Inbound'; Action = 'Allow'; Profile = 'Private'
    InterfaceAlias = $local.InterfaceAlias; LocalAddress = $Address; RemoteAddress = $Subnet
    EdgeTraversalPolicy = 'Block'; Group = 'Personal Cam'
}
Remove-Rules
try {
    New-NetFirewallRule @common -Name $names[0] -DisplayName 'Personal Cam HTTPS' -Protocol TCP -LocalPort 45180 | Out-Null
    New-NetFirewallRule @common -Name $names[1] -DisplayName 'Personal Cam WebRTC' -Protocol UDP -LocalPort 45181-45184 | Out-Null
} catch {
    Remove-Rules
    throw
}
