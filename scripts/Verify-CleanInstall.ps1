# Independent lockfile installation on the project drive; preserves the normal .venv.
[CmdletBinding()]
param([switch]$Live)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot 'Activate-Project.ps1')
Push-Location $projectRoot
try {
    $verificationPath = Join-Path $projectRoot ('tmp\r7-clean-' + [guid]::NewGuid().ToString('N'))
    $runtimePython = Join-Path $projectRoot '.cache\python\cpython-3.12.16-windows-x86_64-none\python.exe'
    & .\.cache\bootstrap\bin\uv.exe venv $verificationPath --python $runtimePython --seed
    if ($LASTEXITCODE) { throw 'Failed to create clean environment.' }
    $env:VIRTUAL_ENV = $verificationPath
    $env:POETRY_VIRTUALENVS_IN_PROJECT = 'false'
    & .\.cache\poetry-tool\Scripts\python.exe -m poetry install --no-interaction
    if ($LASTEXITCODE) { throw 'Clean lock installation failed.' }
    $verificationPython = Join-Path $verificationPath 'Scripts\python.exe'
    & $verificationPython -B scripts\verify_environment.py
    if ($LASTEXITCODE) { throw 'Clean environment verification failed.' }
    & $verificationPython -B -m pip check
    if ($LASTEXITCODE) { throw 'Dependency consistency failed.' }
    $smokeArguments = @('-B', 'scripts\verify_startup.py')
    if ($Live) { $smokeArguments += @('--live', '--groq') }
    & $verificationPython @smokeArguments
    if ($LASTEXITCODE) { throw 'Clean startup acceptance failed.' }
    Write-Host "Verified environment retained at $verificationPath"
} finally {
    Pop-Location
    . (Join-Path $PSScriptRoot 'Activate-Project.ps1')
}
