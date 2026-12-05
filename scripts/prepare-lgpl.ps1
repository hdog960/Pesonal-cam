[CmdletBinding()]
param(
    [string]$Python = '.venv\Scripts\python.exe',
    [string]$Uv = 'uv',
    [string]$Bash = 'C:\msys64\usr\bin\bash.exe'
)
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
$ffmpeg = Get-Verified 'https://ffmpeg.org/releases/ffmpeg-9.1.tar.xz' 'ffmpeg-9.1.tar.xz' '1a4d394ae63d190a526cd052eb4415c156b5c5e2df37efab41a7de0b8fde2433'
$opus = Get-Verified 'https://downloads.xiph.org/releases/opus/opus-1.6.1.tar.gz' 'opus-1.6.1.tar.gz' '6ffcb593207be92584df15b32466ed64bbec99109f007c82205f0194572411a1'
$vpx = Get-Verified 'https://codeload.github.com/webmproject/libvpx/tar.gz/refs/tags/v1.17.0' 'libvpx-1.17.0.tar.gz' '1020f184046187baa2985dbde38e0691f49c44088bca7a1842b0236c6081dc0a'
foreach ($archive in @($ffmpeg, $opus, $vpx)) {
    & tar.exe -xf $archive -C $deps
    if ($LASTEXITCODE) { throw 'Native media source unpack failed' }
}
$env:MSYSTEM = 'UCRT64'
& $Bash --login -c 'bash "$(cygpath -u "$1")" "$(cygpath -u "$2")"' personalcam "$PSScriptRoot\build-media.sh" $deps
if ($LASTEXITCODE) { throw 'The LGPL media library build failed' }
$folder = Join-Path $deps 'installed'
Get-ChildItem -LiteralPath "$folder\bin" -Filter '*.lib' | Copy-Item -Destination "$folder\lib"
$runtimePackage = 'mingw-w64-ucrt-x86_64-libwinpthread-14.0.0.r777.g38da246f8-1-any.pkg.tar.zst'
$runtime = Get-Verified "https://repo.msys2.org/mingw/ucrt64/$runtimePackage" $runtimePackage '742c7fedbc9b519dca35186e19bd657ff5204b2b76f135bdcb9de1387ab0f146'
$runtimeFolder = Join-Path $deps 'winpthreads'
New-Item -ItemType Directory -Path $runtimeFolder -Force | Out-Null
& tar.exe -xf $runtime -C $runtimeFolder
if ($LASTEXITCODE) { throw 'Pinned MinGW threading runtime unpack failed' }
Copy-Item -LiteralPath "$runtimeFolder\ucrt64\bin\libwinpthread-1.dll" -Destination "$folder\bin"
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
$noticeFiles = @{
    'FFmpeg-LICENSE.txt' = "$deps\ffmpeg-9.1\COPYING.LGPLv2.1"
    'Opus-LICENSE.txt' = "$deps\opus-1.6.1\COPYING"
    'libvpx-LICENSE.txt' = "$deps\libvpx-1.17.0\LICENSE"
    'libvpx-PATENTS.txt' = "$deps\libvpx-1.17.0\PATENTS"
    'Winpthreads-LICENSE.txt' = "$runtimeFolder\ucrt64\share\licenses\libwinpthread\COPYING"
}
foreach ($name in $noticeFiles.Keys) {
    Copy-Item -LiteralPath $noticeFiles[$name] -Destination (Join-Path $deps $name) -Force
}
& $pythonPath "$PSScriptRoot\media-inventory.py" "$folder\bin" | Set-Content -LiteralPath "$deps\FFmpeg-BUILD.txt" -Encoding utf8
if ($LASTEXITCODE) { throw 'Unexpected FFmpeg capabilities' }
