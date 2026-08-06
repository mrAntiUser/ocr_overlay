$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $ProjectRoot

$VenvPython = Join-Path $ProjectRoot ".env\Scripts\python.exe"
$Python = if (Test-Path -LiteralPath $VenvPython) { $VenvPython } else { "python" }

& $Python -m unittest discover -s tests -v
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

& $Python -m compileall common core modules tests main.py
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

& $Python -m ruff check common core modules tests main.py
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

& $Python -m mypy common/pipeline.py common/translation.py core/config_schema.py
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
