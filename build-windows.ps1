param(
    [switch]$SkipInstall,
    [switch]$OneFile,
    [switch]$InstallPlaywright
)

$ErrorActionPreference = "Stop"

$Root = $PSScriptRoot
$AppDir = Join-Path $Root "web_downloader_app"
$Requirements = Join-Path $AppDir "requirements.txt"
$EntryPoint = Join-Path $AppDir "main.py"
$DistDir = Join-Path $Root "dist"
$BuildDir = Join-Path $Root "build"
$AppName = "webpage-downloader"

function Get-AppVersion {
    $versionFile = Join-Path $AppDir "app\version.py"
    $content = Get-Content $versionFile -Raw
    if ($content -match '__version__\s*=\s*"([^"]+)"') {
        return $Matches[1]
    }
    return "unknown"
}

function Require-Command {
    param([string]$Name)
    if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) {
        throw "Command not found: $Name. Please install Python 3 and ensure it is on PATH."
    }
}

Require-Command python
Require-Command pip

if (-not (Test-Path $EntryPoint)) {
    throw "Entry point not found: $EntryPoint"
}

$version = Get-AppVersion
Write-Host "Building $AppName v$version" -ForegroundColor Cyan
Write-Host "Project root: $Root"

if (-not $SkipInstall) {
    Write-Host "Installing dependencies..." -ForegroundColor Yellow
    python -m pip install --upgrade pip
    python -m pip install -r $Requirements pyinstaller
}

if ($InstallPlaywright) {
    Write-Host "Installing Playwright Chromium..." -ForegroundColor Yellow
    python -m playwright install chromium
}

Write-Host "Running PyInstaller..." -ForegroundColor Yellow

$pyinstallerArgs = @(
    "--noconfirm",
    "--clean",
    "--windowed",
    "--name", $AppName,
    "--paths", $AppDir,
    "--hidden-import", "lxml.etree",
    "--hidden-import", "lxml._elementpath",
    "--hidden-import", "browser_cookie3"
)

if ($OneFile) {
    $pyinstallerArgs += "--onefile"
}

$pyinstallerArgs += $EntryPoint

Push-Location $Root
try {
    python -m PyInstaller @pyinstallerArgs
} finally {
    Pop-Location
}

if ($OneFile) {
    $exePath = Join-Path $DistDir "$AppName.exe"
} else {
    $exePath = Join-Path $DistDir "$AppName\$AppName.exe"
}

if (-not (Test-Path $exePath)) {
    throw "Build failed: executable not found at $exePath"
}

Write-Host ""
Write-Host "Build succeeded." -ForegroundColor Green
Write-Host "Executable: $exePath"
Write-Host "Version:    v$version"

if (-not $OneFile) {
    Write-Host "Folder:     $(Split-Path $exePath -Parent)"
    Write-Host ""
    Write-Host "Distribute the entire folder:" -ForegroundColor DarkYellow
    Write-Host "  $(Split-Path $exePath -Parent)"
}

if (-not $InstallPlaywright) {
    Write-Host ""
    Write-Host "Note: Rendered HTML mode requires Playwright Chromium." -ForegroundColor DarkYellow
    Write-Host "Run with -InstallPlaywright, or execute:" -ForegroundColor DarkYellow
    Write-Host "  python -m playwright install chromium"
}
