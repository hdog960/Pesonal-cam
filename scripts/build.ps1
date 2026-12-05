[CmdletBinding()]
param([string]$Python = '.venv\Scripts\python.exe')
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
$pythonPath = (Resolve-Path -LiteralPath $Python).Path
& $pythonPath -c 'import av; assert "libx264" not in av.codecs_available, "Run scripts/prepare-lgpl.ps1 before packaging"'
if ($LASTEXITCODE -ne 0) { throw 'The pinned LGPL PyAV wheel is required to build the portable ZIP' }
if (!(Test-Path -LiteralPath 'build/lgpl/FFmpeg-LICENSE.txt')) { throw 'The LGPL build notices are missing' }
& $pythonPath -m PyInstaller --noconfirm --clean scripts/PersonalCam.spec
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller failed' }
$release = Join-Path $PWD 'dist/PersonalCam'
Copy-Item -LiteralPath @('scripts/Firewall.ps1','scripts/Remove-PersonalCam.ps1','docs/SETUP.md','docs/THIRD-PARTY.md') -Destination $release
& $pythonPath scripts/notices.py $release
if ($LASTEXITCODE -ne 0) { throw 'Third-party notices could not be bundled' }
Copy-Item -LiteralPath @('build/lgpl/FFmpeg-LICENSE.txt','build/lgpl/FFmpeg-BUILD.txt') -Destination "$release/licenses"
$zip = Join-Path $PWD 'dist/PersonalCam-1.0.0-rc.1-win-x64.zip'
Compress-Archive -LiteralPath $release -DestinationPath $zip -Force
$hash = (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash.ToLowerInvariant()
Set-Content -Encoding ascii -LiteralPath "$zip.sha256" -Value "$hash  $(Split-Path -Leaf $zip)"
Get-Item -LiteralPath $zip,"$zip.sha256" | Select-Object Name,Length
