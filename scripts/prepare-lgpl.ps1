[CmdletBinding()]
param([string]$Python = '.venv\Scripts\python.exe', [string]$Uv = 'uv')
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$pythonPath = (Resolve-Path -LiteralPath $Python).Path
$deps = Join-Path $root 'build\lgpl'
New-Item -ItemType Directory -Force -Path $deps | Out-Null
function Get-Verified([string]$Url, [string]$Name, [string]$Hash) {
    $file = Join-Path $deps $Name
    if (!(Test-Path -LiteralPath $file) -or (Get-FileHash -Algorithm SHA256 $file).Hash -ne $Hash) {
        Invoke-WebRequest -UseBasicParsing -Uri $Url -OutFile $file
    }
    if ((Get-FileHash -Algorithm SHA256 $file).Hash -ne $Hash) { throw "Checksum mismatch for $Name" }
    $file
}
$tag = 'autobuild-2026-12-04-12-45'
$name = 'ffmpeg-n9.1-10-g918444b930-win64-lgpl-shared-9.1'
$ffmpeg = Get-Verified "https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/download/$tag/$name.zip" "$name.zip" 'a10520afb9358a049ced472f598f4bbefbdf57ae38e0c49e6474518375e264cd'
$folder = Join-Path $deps $name
Expand-Archive -LiteralPath $ffmpeg -DestinationPath $deps -Force
$av = Get-Verified 'https://files.pythonhosted.org/packages/23/01/76b6bf563fe907597cf58f10d10168e93fe588b6db9f2658db87e87efa7e/av-19.0.2.tar.gz' 'av-19.0.2.tar.gz' 'bebbc52598886480f4d861c575dc2b020785d6c04e1308680ddcc545e1b94c66'
& tar.exe -xf $av -C $deps
if ($LASTEXITCODE) { throw 'PyAV source unpack failed' }
$locator = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
$msvc = & $locator -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (!$msvc) { throw 'An MSVC x64 build environment is required for building PyAV from source' }
$developer = Join-Path $msvc 'Common7\Tools\VsDevCmd.bat'
$source = Join-Path $deps 'av-19.0.2'
$recipe = Join-Path $deps 'build-av.cmd'
@"
@echo off
call "$developer" -arch=x64
if errorlevel 1 exit /b 1
set DISTUTILS_USE_SDK=1
set MSSdk=1
cd /d "$source"
"$pythonPath" setup.py "--ffmpeg-dir=$folder" bdist_wheel
exit /b %errorlevel%
"@ | Set-Content -Encoding ascii -LiteralPath $recipe
& $recipe
if ($LASTEXITCODE) { throw 'PyAV build failed' }
$rawWheel = (Get-ChildItem -LiteralPath "$source\dist" -Filter 'av-19.0.2-*.whl' | Select-Object -First 1).FullName
$wheelDir = Join-Path $deps 'wheel'
& $pythonPath -m delvewheel repair --no-mangle-all --add-path "$folder\bin" --wheel-dir $wheelDir $rawWheel
if ($LASTEXITCODE) { throw 'PyAV wheel repair failed' }
$wheel = (Get-ChildItem -LiteralPath $wheelDir -Filter 'av-19.0.2-*.whl' | Select-Object -First 1).FullName
& $Uv pip install --python $pythonPath --reinstall --no-deps $wheel
if ($LASTEXITCODE) { throw 'PyAV wheel deployment failed' }
Copy-Item -LiteralPath "$folder\LICENSE.txt" -Destination "$deps\FFmpeg-LICENSE.txt" -Force
& "$folder\bin\ffmpeg.exe" -version | Set-Content -LiteralPath "$deps\FFmpeg-BUILD.txt" -Encoding utf8
& $pythonPath -c 'import av; assert {"dshow"} <= av.formats_available and {"libvpx", "libopus"} <= av.codecs_available and "libx264" not in av.codecs_available'
if ($LASTEXITCODE) { throw 'Unexpected FFmpeg capabilities' }
