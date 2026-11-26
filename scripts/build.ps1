param([string]$DistPath = 'dist')
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
& .\.venv\Scripts\python.exe -m pytest
if ($LASTEXITCODE -ne 0) { throw 'Tests failed' }
$savedBuildPath = $env:PATH
$env:PATH = "$PWD\.venv\Scripts;$PWD\.venv\Lib\site-packages\PySide6;$env:SystemRoot\System32;$env:SystemRoot"
& .\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --windowed --onedir --name RoninSCDiagnostics --distpath $DistPath --icon src/ronin_sc/assets/ronin.ico --add-data 'src/ronin_sc/assets:ronin_sc/assets' --paths src run_app.py
$env:PATH = $savedBuildPath
if ($LASTEXITCODE -ne 0) { throw 'Build failed' }
Write-Host "Result: $DistPath\RoninSCDiagnostics\RoninSCDiagnostics.exe"
