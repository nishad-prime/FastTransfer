# Removes the FastTransfer shortcuts.  powershell -ExecutionPolicy Bypass -File .\uninstall.ps1

$ErrorActionPreference = "SilentlyContinue"

$targets = @(
    (Join-Path ([Environment]::GetFolderPath("Programs")) "FastTransfer.lnk"),
    (Join-Path ([Environment]::GetFolderPath("Desktop")) "FastTransfer.lnk")
)

foreach ($target in $targets) {
    if (Test-Path $target) {
        Remove-Item $target -Force
        Write-Host "Removed $target"
    }
}

Write-Host "Shortcuts removed. Your shared folder and settings were left untouched."
