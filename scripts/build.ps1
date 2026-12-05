[CmdletBinding()]
param([string]$Python = '.venv\Scripts\python.exe')
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
$pythonPath = (Resolve-Path -LiteralPath $Python).Path
$version = & $pythonPath -c 'import tomllib; print(tomllib.load(open("pyproject.toml", "rb"))["project"]["version"])'
if ($LASTEXITCODE -ne 0 -or $version -notmatch '^\d+\.\d+\.\d+(rc\d+)?$') { throw 'Unexpected app version' }
$tagVersion = $version -replace 'rc(\d+)$', '-rc.$1'
$timestamp = git log -1 --format=%ct
if ($LASTEXITCODE -ne 0 -or !$timestamp) { throw 'Build from a Git checkout to record the source date' }
$env:SOURCE_DATE_EPOCH = $timestamp
& $pythonPath -c 'import av; assert "libx264" not in av.codecs_available, "Run scripts/prepare-lgpl.ps1 before packaging"'
if ($LASTEXITCODE -ne 0) { throw 'The pinned LGPL PyAV wheel is required to build the portable ZIP' }
if (!(Test-Path -LiteralPath 'build/lgpl/FFmpeg-LICENSE.txt')) { throw 'The LGPL build notices are missing' }
& $pythonPath -m PyInstaller --noconfirm --clean scripts/PersonalCam.spec
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller failed' }
$release = Join-Path $PWD 'dist/PersonalCam'
Copy-Item -LiteralPath @('scripts/Firewall.ps1','scripts/Remove-PersonalCam.ps1','docs/SETUP.md','docs/THIRD-PARTY.md') -Destination $release
& $pythonPath scripts/notices.py $release
if ($LASTEXITCODE -ne 0) { throw 'Third-party notices could not be bundled' }
$notices = @('FFmpeg-LICENSE.txt','FFmpeg-BUILD.txt','Opus-LICENSE.txt','libvpx-LICENSE.txt','libvpx-PATENTS.txt','Winpthreads-LICENSE.txt')
Copy-Item -LiteralPath ($notices | ForEach-Object { Join-Path 'build/lgpl' $_ }) -Destination "$release/licenses"
$zip = Join-Path $PWD "dist/PersonalCam-$tagVersion-win-x64.zip"
& $pythonPath scripts/archive.py $release $zip $timestamp
if ($LASTEXITCODE -ne 0) { throw 'Portable ZIP generation failed' }

$sourceFolder = Join-Path $PWD 'build/PersonalCam-media-source'
New-Item -ItemType Directory -Path $sourceFolder -Force | Out-Null
$sourceInputs = @('ffmpeg-9.1.tar.xz','opus-1.6.1.tar.gz','libvpx-1.17.0.tar.gz','av-19.0.2.tar.gz') + $notices
Copy-Item -LiteralPath ($sourceInputs | ForEach-Object { Join-Path 'build/lgpl' $_ }) -Destination $sourceFolder
Copy-Item -LiteralPath @('scripts/build-media.sh','scripts/prepare-lgpl.ps1','docs/THIRD-PARTY.md') -Destination $sourceFolder
$sourceArchive = Join-Path $PWD "dist/PersonalCam-$tagVersion-media-source.zip"
& $pythonPath scripts/archive.py $sourceFolder $sourceArchive $timestamp
if ($LASTEXITCODE -ne 0) { throw 'Corresponding media source ZIP generation failed' }
Get-Item -LiteralPath $zip,"$zip.sha256",$sourceArchive,"$sourceArchive.sha256" | Select-Object Name,Length
