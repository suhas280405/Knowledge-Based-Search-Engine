# Run from PowerShell; all generated files stay inside the checkout.
[CmdletBinding()]
param([string]$BootstrapPython = 'python')
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot 'Activate-Project.ps1') -StorageOnly
Push-Location $projectRoot
try {
    $uvPath = Join-Path $projectRoot '.cache\bootstrap\bin\uv.exe'
    if (-not (Test-Path -LiteralPath $uvPath)) {
        $env:PIP_REQUIRE_VIRTUALENV = 'false'
        try {
            & $BootstrapPython -m pip install --target .cache\bootstrap 'uv==0.13.14'
            if ($LASTEXITCODE) { throw 'Failed to bootstrap uv.' }
        } finally { $env:PIP_REQUIRE_VIRTUALENV = 'true' }
    }
    $runtimePython = Join-Path $projectRoot '.cache\python\cpython-3.12.16-windows-x86_64-none\python.exe'
    if (-not (Test-Path -LiteralPath $runtimePython)) {
        & $uvPath python install 3.12.16 --no-registry --no-bin
        if ($LASTEXITCODE) { throw 'Failed to install project-local Python.' }
    }
    if (-not (Test-Path -LiteralPath '.venv')) {
        & $uvPath venv .venv --python $runtimePython --seed
        if ($LASTEXITCODE) { throw 'Failed to create environment.' }
    }
    . (Join-Path $PSScriptRoot 'Activate-Project.ps1')
    $poetryPython = Join-Path $projectRoot '.cache\poetry-tool\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $poetryPython)) {
        & $uvPath venv .cache\poetry-tool --python $runtimePython
        if ($LASTEXITCODE) { throw 'Failed to create tooling environment.' }
    }
    & $uvPath pip install --python $poetryPython 'poetry==2.2.1'
    if ($LASTEXITCODE) { throw 'Failed to install Poetry.' }
    & $poetryPython -m poetry check --lock
    if ($LASTEXITCODE) { throw 'Lockfile validation failed.' }
    & $poetryPython -m poetry install --no-interaction
    if ($LASTEXITCODE) { throw 'Dependency installation failed.' }
    python -m pip check
    if ($LASTEXITCODE) { throw 'Dependency consistency check failed.' }
} finally { Pop-Location }
