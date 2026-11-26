# Creates Start Menu + Desktop shortcuts for FastTransfer.
# Run from anywhere:  powershell -ExecutionPolicy Bypass -File .\install.ps1

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$main = Join-Path $root "main.py"
$icon = Join-Path $root "assets\fasttransfer.ico"

if (-not (Test-Path $main)) {
    throw "main.py not found next to this script ($main)."
}

# Prefer pythonw.exe so no console window appears.
$python = (& python -c "import sys; print(sys.executable)" 2>$null)
if (-not $python) {
    throw "Python was not found on PATH."
}
$python = $python.Trim()
if (-not (Test-Path $python)) {
    throw "Python was not found at $python."
}
$pythonw = Join-Path (Split-Path $python) "pythonw.exe"
if (-not (Test-Path $pythonw)) { $pythonw = $python }

# Make sure the runtime dependencies are present.
Write-Host "Checking Python packages..."
& $python -m pip install --quiet --disable-pip-version-check qrcode pillow

if (-not (Test-Path $icon)) {
    Write-Host "Generating icon..."
    & $python (Join-Path $root "tools\make_icon.py")
}

function New-Shortcut {
    param([string]$Path, [string]$Description)

    $shell = New-Object -ComObject WScript.Shell
    $shortcut = $shell.CreateShortcut($Path)
    $shortcut.TargetPath = $pythonw
    $shortcut.Arguments = '"' + $main + '"'
    $shortcut.WorkingDirectory = $root
    $shortcut.IconLocation = "$icon,0"
    $shortcut.Description = $Description
    $shortcut.Save()
    Write-Host "Created $Path"
}

$startMenu = [Environment]::GetFolderPath("Programs")
New-Shortcut -Path (Join-Path $startMenu "FastTransfer.lnk") -Description "Send files to nearby devices on your local network"

$desktop = [Environment]::GetFolderPath("Desktop")
New-Shortcut -Path (Join-Path $desktop "FastTransfer.lnk") -Description "Send files to nearby devices on your local network"

Write-Host ""
Write-Host "Done. Launch FastTransfer from the Start Menu."
Write-Host "If Windows Firewall asks, allow access (Private, and Public if your Wi-Fi is public)."
