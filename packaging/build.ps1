$ErrorActionPreference = "Stop"
Set-Location -LiteralPath (Split-Path $PSScriptRoot -Parent)
$python = ".\.venv\Scripts\python.exe"
$data = @('--add-data', 'huaxu/ui:huaxu/ui')
# Some Python distributions load a supplemental trust policy next to ssl.py.
$pem = & $python -c "from pathlib import Path; import ssl; print(Path(ssl.__file__).with_name('codex-rejected-cas.pem'))"
if ($LASTEXITCODE) { throw 'Could not locate Python TLS library' }
if (Test-Path -LiteralPath $pem -PathType Leaf) {
    $data += @('--add-data', "$($pem):.")
}
& $python -m PyInstaller --noconfirm --windowed --onedir --icon huaxu/ui/huaxu.ico --name Huaxu @data --log-level WARN huaxu/__main__.py
if ($LASTEXITCODE) { throw 'PyInstaller failed' }
& $python -m tests.check_tls
if ($LASTEXITCODE) { throw 'Frozen HTTPS initialization failed' }
& $python packaging/installer.py
if ($LASTEXITCODE) { throw 'MSI build failed' }
