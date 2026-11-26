# Optional: allow FastTransfer through Windows Firewall.
# Right-click PowerShell -> "Run as administrator", then:
#   powershell -ExecutionPolicy Bypass -File .\firewall.ps1
#
# The rules cover Private *and* Public profiles: Windows often classifies a
# home/office Wi-Fi as "Public", and without the Public rule inbound transfers
# are silently blocked.

$ErrorActionPreference = "Stop"

$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = New-Object Security.Principal.WindowsPrincipal($identity)
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw "Run this script in an elevated (administrator) PowerShell window."
}

$python = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $python) { throw "Python was not found on PATH." }

$programs = @($python)
$pythonw = Join-Path (Split-Path $python) "pythonw.exe"
if (Test-Path $pythonw) { $programs += $pythonw }

Get-NetFirewallRule -DisplayName "FastTransfer*" -ErrorAction SilentlyContinue | Remove-NetFirewallRule

foreach ($exe in $programs) {
    $label = Split-Path $exe -Leaf
    New-NetFirewallRule -DisplayName "FastTransfer ($label)" -Direction Inbound -Action Allow `
        -Program $exe -Profile Private,Public | Out-Null
    Write-Host "Allowed $exe (Private + Public networks)"
}

New-NetFirewallRule -DisplayName "FastTransfer (discovery)" -Direction Inbound -Action Allow `
    -Protocol UDP -LocalPort 8766 -Profile Private,Public | Out-Null

Write-Host "Firewall rules added. Restart FastTransfer, then scan the QR code again."
