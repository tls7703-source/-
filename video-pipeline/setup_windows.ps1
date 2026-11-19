# One-time setup for Windows (PowerShell). Installs Python and ffmpeg via winget if missing.
if (-not (Get-Command python -ErrorAction SilentlyContinue)) { winget install -e --id Python.Python.3.12 }
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) { winget install -e --id Gyan.FFmpeg }
Write-Host "Done. Open a NEW terminal, then run: python pipeline.py check --project <your folder>"
