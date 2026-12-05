$ErrorActionPreference = 'Stop'
if (Get-Process -Name PersonalCam,PersonalCamCapture -ErrorAction SilentlyContinue) {
    throw 'Close Personal Cam before removing its local data and firewall rules.'
}
$firewall = Join-Path $PSScriptRoot 'Firewall.ps1'
$powershell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
$arguments = '-NoProfile -NonInteractive -ExecutionPolicy RemoteSigned -File "' + $firewall + '" -Remove'
$result = Start-Process -FilePath $powershell -ArgumentList $arguments -Verb RunAs -WindowStyle Hidden -PassThru -Wait
if ($result.ExitCode -ne 0) { throw 'Windows firewall rules could not be removed.' }
$base = (Get-Item -LiteralPath $env:LOCALAPPDATA).FullName
$data = Join-Path $base 'PersonalCam'
if (Test-Path -LiteralPath $data) {
    $entry = Get-Item -LiteralPath $data -Force
    if ($entry.FullName -ne $data -or ($entry.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw 'The Personal Cam data path is not a regular local directory.'
    }
    foreach ($name in @('private.dat', 'private.new')) {
        $file = Join-Path $entry.FullName $name
        if (Test-Path -LiteralPath $file -PathType Leaf) { Remove-Item -LiteralPath $file }
    }
    Get-ChildItem -LiteralPath $entry.FullName -Filter 'personal-cam-*.pem' -File |
        ForEach-Object { Remove-Item -LiteralPath $_.FullName }
    if (!(Get-ChildItem -LiteralPath $entry.FullName -Force | Select-Object -First 1)) { $entry.Delete() }
}
Write-Output 'Personal Cam data and firewall rules were removed. Remove the portable folder and the iPhone CA and icon.'
