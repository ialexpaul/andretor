# ==============================================================================
# FARRO MENDEZ — IPA Platform: arranque local
#   .\iniciar.ps1             -> servidor + chat web (http://localhost:8000/chat)
#   .\iniciar.ps1 -WhatsApp   -> además abre un túnel ngrok y te da la URL del webhook
# ==============================================================================
param([switch]$WhatsApp)

Set-Location $PSScriptRoot
$py = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    Write-Host "[ERROR] No existe .venv. Ejecuta:  python -m venv .venv ; .\.venv\Scripts\python.exe -m pip install -r requirements.txt" -ForegroundColor Red
    exit 1
}
if (-not (Test-Path ".env")) { Write-Host "[ERROR] Falta el archivo .env (copia .env.example y complétalo)." -ForegroundColor Red; exit 1 }

# El servidor solo lee .env al arrancar: si ya hay uno en el puerto 8000, avisar.
$ocupado = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
if ($ocupado) {
    Write-Host "[AVISO] El puerto 8000 ya está en uso (PID $($ocupado.OwningProcess))." -ForegroundColor Yellow
    Write-Host "        Si cambiaste .env, ciérralo (Ctrl+C en su terminal o Stop-Process -Id $($ocupado.OwningProcess)) y vuelve a ejecutar este script." -ForegroundColor Yellow
    exit 1
}

$env:PYTHONIOENCODING = "utf-8"
Write-Host "[OK] Iniciando servidor en una ventana nueva..." -ForegroundColor Green
Start-Process -FilePath $py -ArgumentList "-m","uvicorn","app.main:app","--port","8000" -WorkingDirectory $PSScriptRoot

# Esperar a que responda
$listo = $false
for ($i = 0; $i -lt 160; $i++) {   # hasta ~2 min: al arrancar indexa el catálogo en pgvector
    Start-Sleep -Milliseconds 750
    try { if ((Invoke-RestMethod http://localhost:8000/health -TimeoutSec 2).status -eq "healthy") { $listo = $true; break } } catch {}
}
if (-not $listo) { Write-Host "[ERROR] El servidor no respondió. Revisa la ventana que se abrió." -ForegroundColor Red; exit 1 }

Write-Host ""
Write-Host "  Chat web : http://localhost:8000/chat" -ForegroundColor Cyan
Write-Host "  API docs : http://localhost:8000/docs" -ForegroundColor Cyan

if ($WhatsApp) {
    $ngrok = (Get-Command ngrok -ErrorAction SilentlyContinue).Source
    if (-not $ngrok -and (Test-Path "C:\ngrox\ngrok.exe")) { $ngrok = "C:\ngrox\ngrok.exe" }
    if (-not $ngrok) { Write-Host "[ERROR] No encuentro ngrok.exe" -ForegroundColor Red; exit 1 }

    Start-Process -FilePath $ngrok -ArgumentList "http","8000"
    $url = $null
    for ($i = 0; $i -lt 30 -and -not $url; $i++) {
        Start-Sleep -Seconds 1
        try { $url = (Invoke-RestMethod http://127.0.0.1:4040/api/tunnels).tunnels | Where-Object { $_.public_url -like "https://*" } | Select-Object -First 1 -ExpandProperty public_url } catch {}
    }
    if (-not $url) {
        Write-Host "[ERROR] ngrok no abrió el túnel. Si es la primera vez: ngrok config add-authtoken <TU_TOKEN> (dashboard.ngrok.com)" -ForegroundColor Red
        exit 1
    }
    $webhook = "$url/webhook"
    Set-Clipboard -Value $webhook
    Write-Host ""
    Write-Host "  WEBHOOK  : $webhook   (copiado al portapapeles)" -ForegroundColor Green
    Write-Host "  Pégalo en Twilio > Messaging > Try it out > WhatsApp Sandbox settings > 'When a message comes in' (método POST) y Save." -ForegroundColor Green
    Write-Host "  OJO: la URL de ngrok cambia cada vez que reinicias ngrok (plan gratis)." -ForegroundColor Yellow
}
