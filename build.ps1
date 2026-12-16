$ErrorActionPreference = "Continue"

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

Write-Host "Gerando icone..."
python tools\make_icon.py
if ($LASTEXITCODE -ne 0) { throw "Falha ao gerar o icone (codigo $LASTEXITCODE)" }

Write-Host "Compilando executavel com PyInstaller..."
if (Test-Path build) { Remove-Item build -Recurse -Force }
if (Test-Path dist\SoundPop.exe) { Remove-Item dist\SoundPop.exe -Force }

python -m PyInstaller `
  --noconfirm `
  --clean `
  --onefile `
  --windowed `
  --name SoundPop `
  --icon assets\icon.ico `
  --add-data "assets\icon.ico;assets" `
  --version-file version_info.txt `
  soundpop.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller falhou (codigo $LASTEXITCODE)" }

$isccCandidates = @(
  "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
  "C:\Program Files\Inno Setup 6\ISCC.exe",
  "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
)
$iscc = $isccCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) {
  $cmd = Get-Command iscc -ErrorAction SilentlyContinue
  if ($cmd) { $iscc = $cmd.Source }
}

if ($iscc) {
  Write-Host "Gerando instalador com Inno Setup..."
  & $iscc "installer\SoundPop.iss"
  if ($LASTEXITCODE -ne 0) { throw "Inno Setup falhou (codigo $LASTEXITCODE)" }
  Write-Host "Build concluida."
} else {
  Write-Warning "Inno Setup (ISCC.exe) nao encontrado. Instalador nao gerado."
}

Get-ChildItem dist -Recurse -Include *.exe | Select-Object FullName, Length
