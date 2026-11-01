# Esegue tutte le combinazioni motore/provider, ognuna in un processo separato.
$ErrorActionPreference = 'Continue'
$root = $PSScriptRoot
$py = Join-Path $root '.venv\Scripts\python.exe'
$res = Join-Path $root 'risultati'
New-Item -ItemType Directory -Force "$res\wav","$res\log","$res\json" | Out-Null
foreach ($engine in 'piper','kokoro') {
  foreach ($prov in 'cpu','directml') {
    $tag = "${engine}_$prov"
    & $py -I (Join-Path $root 'bench_tts.py') --engine $engine --provider $prov `
      --modelli (Join-Path $root 'modelli') --testo (Join-Path $root 'testo_prova.txt') `
      --out "$res\wav" --json "$res\json\$tag.json" 2> "$res\log\$tag.log"
    "$tag -> exit $LASTEXITCODE"
  }
}
