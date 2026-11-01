# Varianti: senza debug, con 4/2/1 thread, solo CPU. Parte quando run_all.ps1 è finito.
$root = $PSScriptRoot
while (Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" | Where-Object { $_.CommandLine -match 'run_all\.ps1' }) { Start-Sleep -Seconds 10 }
$py = Join-Path $root '.venv\Scripts\python.exe'
$res = Join-Path $root 'risultati_varianti'
New-Item -ItemType Directory -Force "$res\wav","$res\log","$res\json" | Out-Null
foreach ($engine in 'piper','kokoro') {
  foreach ($t in 4,2,1) {
    $tag = "${engine}_cpu_t${t}_nodebug"
    & $py -I (Join-Path $root 'bench_tts.py') --engine $engine --provider cpu --threads $t --no-debug `
      --modelli (Join-Path $root 'modelli') --testo (Join-Path $root 'testo_prova.txt') `
      --out "$res\wav\$tag" --json "$res\json\$tag.json" 2> "$res\log\$tag.log"
    "$tag -> exit $LASTEXITCODE"
  }
}
