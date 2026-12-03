# One-time Gemini login, per IT how-to "How to use Gemini for local testing" (25 Nov 2026).
# Uses ONLY the two gcloud commands from that guide. Each opens your browser:
# sign in with your @redadair.com.au account (never a personal account).
#
# The login is saved inside this project in .gcloud\,
# so nothing is stored elsewhere on the PC and the Docker containers can read it.
#
# Run from the project folder:   powershell -ExecutionPolicy Bypass -File scripts\gcloud-login.ps1

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$cfg = Join-Path $root ".gcloud"
New-Item -ItemType Directory -Force $cfg | Out-Null
$env:CLOUDSDK_CONFIG = $cfg

$gcloud = (Get-Command gcloud -ErrorAction SilentlyContinue).Source
if (-not $gcloud) { $gcloud = "$env:LOCALAPPDATA\Google\Cloud SDK\google-cloud-sdk\bin\gcloud.cmd" }
if (-not (Test-Path $gcloud)) { throw "gcloud not found. Install the Google Cloud CLI first." }

& $gcloud auth login
& $gcloud config set project gemini-api-keys-1
& $gcloud auth application-default login

$adc = Join-Path $cfg "application_default_credentials.json"
if (Test-Path $adc) {
    Write-Host "`nDone. Login saved in $adc (git-ignored - never upload or share it)." -ForegroundColor Green
} else {
    Write-Host "`nApplication-default login did not complete - run this script again." -ForegroundColor Red
}
