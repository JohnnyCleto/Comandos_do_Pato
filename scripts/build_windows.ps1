# Executar na raiz do projeto com ambiente virtual ativado:
# powershell -ExecutionPolicy Bypass -File .\scripts\build_windows.ps1
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

if (-not (Test-Path "requirements.txt")) { throw "requirements.txt nao encontrado." }
if (-not (Test-Path "sounds")) { throw "Pasta sounds nao encontrada." }

python -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw "Falha ao instalar as dependencias do jogo." }
python -m pip install pyinstaller
if ($LASTEXITCODE -ne 0) { throw "Falha ao instalar o PyInstaller." }

python -m PyInstaller --noconfirm --clean --onefile --windowed --name Comandos_do_Pato --add-data "sounds;sounds" main.py
if ($LASTEXITCODE -ne 0) { throw "Falha ao compilar o jogo." }
Write-Host "Executavel gerado em dist\Comandos_do_Pato.exe (com musicas e efeitos incluidos)." -ForegroundColor Green
