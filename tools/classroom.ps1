# Run from any folder. Do not activate or change the global Python environment.
param(
    [ValidateSet("doctor","pack","check","python")] [string]$Action="doctor",
    [string]$File,
    [string]$Python,
    [switch]$StartDocker
)
$ErrorActionPreference="Stop"
$root=Split-Path $PSScriptRoot -Parent
Set-Location -LiteralPath $root
$env:PYTHONUTF8="1"
$env:Path += ";$env:SystemRoot\System32;$env:ProgramFiles\Docker\Docker\resources\bin"
$candidates=@("$root\.venv\Scripts\python.exe")
if ($env:VIRTUAL_ENV) { $candidates+="$env:VIRTUAL_ENV\Scripts\python.exe" }
if ($env:CONDA_PREFIX) { $candidates+="$env:CONDA_PREFIX\python.exe" }
if (!$Python -and (Get-Command py.exe -ErrorAction SilentlyContinue)) {
    try { $candidates+=(& py.exe -3.13 -c "import sys;print(sys.executable)" 2>$null) } catch {}
}
$candidates+=@(Get-Command python.exe -All -ErrorAction SilentlyContinue | ForEach-Object Source)
$candidates+=@(Get-ChildItem "$env:LOCALAPPDATA\Programs\Python\Python*\python.exe" -ErrorAction SilentlyContinue | ForEach-Object FullName)
if (Test-Path "$HOME\.conda\environments.txt") {
    $candidates+=@(Get-Content "$HOME\.conda\environments.txt" | ForEach-Object { "$_\python.exe" })
}
if ($Python) { $candidates=@($Python) }
$selected=$null
foreach ($exe in ($candidates | Select-Object -Unique)) {
    if (!$exe -or $exe -match '\\WindowsApps\\' -or !(Test-Path -LiteralPath $exe -PathType Leaf)) { continue }
    $ver=& $exe -c "import sys;print('%s.%s'%sys.version_info[:2])"
    if ($LASTEXITCODE -ne 0) { continue }
    if ($ver -eq "3.13") { $selected=$exe; break }
    if (!$selected -and $ver -match '^3\.(9|1[0-9])$' -and $Action -in @("pack","check")) { $selected=$exe }
}
if (!$selected) { throw "Python missing. Supply -Python <python.exe> or install Python 3.13. See INSTALL_WITH_OPENCODE.md" }
if ($Action -eq "python") { Write-Output $selected; exit 0 }
if ($Action -eq "doctor") {
    if ($StartDocker -and (Get-Command docker.exe -ErrorAction SilentlyContinue) -and (Test-Path "$env:ProgramFiles\Docker\Docker\Docker Desktop.exe")) {
        & $selected tools/classroom_doctor.py --engine-only
        if ($LASTEXITCODE -ne 0) { Start-Process "$env:ProgramFiles\Docker\Docker\Docker Desktop.exe" -WindowStyle Hidden
            for ($i=0; $i -lt 12; $i++) {
                Start-Sleep -Seconds 3
                & $selected tools/classroom_doctor.py --engine-only
                if ($LASTEXITCODE -eq 0) { break }
            }
        }
    }
    & $selected tools/classroom_doctor.py
} elseif ($Action -eq "pack") {
    if (!$File) { throw "Specify -File <output.zip>" }
    $folder="我的实训/第十三张借书证"
    & $selected tools/classroom_zip.py pack $folder $File
} else {
    if (!$File) { throw "Specify -File <input.zip>" }
    & $selected tools/classroom_zip.py check $File
}
exit $LASTEXITCODE
