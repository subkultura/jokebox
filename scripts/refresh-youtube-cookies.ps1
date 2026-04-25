#Requires -Version 5.1
<#
.SYNOPSIS
    Refreshes YouTube cookies by opening Chrome with the Jokebox profile.
.DESCRIPTION
    Opens Chrome in a dedicated user profile, navigates to YouTube, and keeps
    the session warm so cookies stay valid. Run this daily or schedule it
    via Task Scheduler to prevent cookie expiration.

    First-time setup:
    1. Run this script manually
    2. Log into YouTube in the opened Chrome window
    3. Export cookies to cookies/youtube_cookies.json using a cookie exporter extension
    4. Set YOUTUBE_COOKIES_FILE=cookies/youtube_cookies.json in your .env
#>

$ErrorActionPreference = "Stop"

$ProfileDir = "$PSScriptRoot\..\cookies\chrome-profile"
$CookieFile = "$PSScriptRoot\..\cookies\youtube_cookies.json"

# Ensure profile directory exists
New-Item -ItemType Directory -Force -Path $ProfileDir | Out-Null

# Find Chrome
$ChromePaths = @(
    "${env:ProgramFiles}\Google\Chrome\Application\chrome.exe",
    "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe",
    "${env:LOCALAPPDATA}\Google\Chrome\Application\chrome.exe"
)

$Chrome = $ChromePaths | Where-Object { Test-Path $_ } | Select-Object -First 1

if (-not $Chrome) {
    Write-Error "Chrome not found. Install Google Chrome or update the path in this script."
    exit 1
}

Write-Host "Opening Chrome with Jokebox profile..." -ForegroundColor Cyan
Write-Host "Profile directory: $ProfileDir" -ForegroundColor Gray
Write-Host "Cookie file: $CookieFile" -ForegroundColor Gray
Write-Host ""
Write-Host "If this is your first run, log into YouTube and export cookies to:" -ForegroundColor Yellow
Write-Host "  $CookieFile" -ForegroundColor Yellow
Write-Host ""

& $Chrome `
    --user-data-dir="$ProfileDir" `
    --no-first-run `
    --no-default-browser-check `
    "https://www.youtube.com" `
    | Out-Null

Write-Host "Chrome closed. Cookies refreshed." -ForegroundColor Green
