param(
    [switch]$RebuildLauncher
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

Write-Host "==================================================" -ForegroundColor Cyan
Write-Host "  XeFu-USB-Patcher — Setup" -ForegroundColor Cyan
Write-Host "==================================================" -ForegroundColor Cyan

# 1. Find Python 3.10+
$PyExe = $null
foreach ($cand in @("py", "python", "python3")) {
    $cmd = Get-Command $cand -ErrorAction SilentlyContinue
    if ($cmd) {
        try {
            $ver = & $cmd.Source -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')" 2>$null
            if ($ver) {
                $parts = $ver.Split(".")
                if ([int]$parts[0] -ge 3 -and [int]$parts[1] -ge 10) {
                    $PyExe = $cmd.Source
                    break
                }
            }
        } catch {}
    }
}

if (-not $PyExe) {
    Write-Host "[ERROR] Python 3.10+ is required on PATH (https://www.python.org/downloads/)." -ForegroundColor Red
    exit 1
}
Write-Host "[1/4] Python detected: $PyExe" -ForegroundColor Green

# 2. Create .venv & install dependencies
$VenvDir = Join-Path $Root ".venv"
$VenvPython = Join-Path $VenvDir "Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
    Write-Host "[2/4] Creating virtual environment (.venv)..." -ForegroundColor Yellow
    & $PyExe -m venv $VenvDir
} else {
    Write-Host "[2/4] Existing .venv found." -ForegroundColor Green
}

Write-Host "      Installing/updating dependencies (requirements.txt)..."
& $VenvPython -m pip install --upgrade pip --quiet
& $VenvPython -m pip install -r (Join-Path $Root "requirements.txt") --quiet

# 3. Check precompiled launcher or optionally compile via WSL + xsdk
$LauncherOut = Join-Path $Root "build\launcher\default.xex"
$FallbackLauncher = Join-Path $Root "assets\default.xex"
$NeedBuild = $RebuildLauncher -or (-not (Test-Path $LauncherOut) -and -not (Test-Path $FallbackLauncher))

if ($NeedBuild) {
    $WslCmd = Get-Command wsl.exe -ErrorAction SilentlyContinue
    if ($WslCmd) {
        Write-Host "[3/4] Compiling launcher/default.xex via WSL + xsdk..." -ForegroundColor Yellow
        $WslRoot = [regex]::Replace(($Root -replace '\\', '/'), '^([A-Za-z]):', { param($m) '/mnt/' + $m.Groups[1].Value.ToLower() })
        wsl.exe --exec bash -c "cd '$WslRoot' && cmake -S launcher -B build/launcher -DCMAKE_TOOLCHAIN_FILE=/home/estan/Xbox-360-SDK/cmake/xsdk.cmake && cmake --build build/launcher"
        if ($LASTEXITCODE -ne 0) {
            Write-Host "[ERROR] WSL compilation of default.xex failed." -ForegroundColor Red
            exit 1
        }
        if ($RebuildLauncher) {
            New-Item -ItemType Directory -Force (Join-Path $Root "assets") | Out-Null
            Copy-Item $LauncherOut $FallbackLauncher -Force
            Write-Host "      Updated assets\default.xex" -ForegroundColor Green
        }
    } else {
        Write-Host "[WARN] Neither assets\default.xex nor WSL+xsdk was found." -ForegroundColor Yellow
    }
} elseif (Test-Path $LauncherOut) {
    Write-Host "[3/4] Launcher ready: $LauncherOut" -ForegroundColor Green
} else {
    Write-Host "[3/4] Precompiled launcher ready: $FallbackLauncher" -ForegroundColor Green
}

# 4. Verify GUI & tool imports
Write-Host "[4/4] Verifying GUI and patcher modules..." -ForegroundColor Yellow
& $VenvPython -c "import customtkinter, PIL, cryptography, py7zr; import sys; sys.path.insert(0, 'tools'); sys.path.insert(0, 'gui'); import xex_lib, patch_xefu, game_loader, build_usb_package, compat_db, i18n, compat_dialogs; print('      Imports OK')"

if (Test-Path (Join-Path $Root "Hacked_Xefu_Pack\Compatibility")) {
    Write-Host "      XeFu pack auto-detected at Hacked_Xefu_Pack\Compatibility" -ForegroundColor Green
} else {
    Write-Host "      Note: place your XeFu Compatibility folder under Hacked_Xefu_Pack\Compatibility\" -ForegroundColor Yellow
    Write-Host "            or select any Compatibility folder / .zip / .7z inside the GUI." -ForegroundColor Yellow
}

Write-Host ""
Write-Host "Setup complete! Double-click 'start.bat' (or 'iniciar.bat') to open XeFu-USB-Patcher." -ForegroundColor Cyan
