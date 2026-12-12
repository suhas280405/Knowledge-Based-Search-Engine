# Activate with: . .\scripts\Activate-Project.ps1
# These settings affect this PowerShell process and its children only.
[CmdletBinding()]
param([switch]$StorageOnly)

$projectRoot = Split-Path -Parent $PSScriptRoot
$venvPath = Join-Path $projectRoot '.venv'
$cacheRoot = Join-Path $projectRoot '.cache'
$tempRoot = Join-Path $projectRoot 'tmp'

$storagePaths = @{
    PIP_CACHE_DIR               = Join-Path $cacheRoot 'pip'
    UV_CACHE_DIR                = Join-Path $cacheRoot 'uv'
    UV_PYTHON_INSTALL_DIR       = Join-Path $cacheRoot 'python'
    UV_PYTHON_BIN_DIR           = Join-Path $cacheRoot 'bin'
    UV_TOOL_DIR                 = Join-Path $cacheRoot 'tools'
    POETRY_CACHE_DIR            = Join-Path $cacheRoot 'poetry'
    XDG_CACHE_HOME             = $cacheRoot
    HF_HOME                    = Join-Path $cacheRoot 'huggingface'
    HF_HUB_CACHE               = Join-Path $cacheRoot 'huggingface\hub'
    HF_DATASETS_CACHE          = Join-Path $cacheRoot 'huggingface\datasets'
    SENTENCE_TRANSFORMERS_HOME = Join-Path $cacheRoot 'sentence-transformers'
    TORCH_HOME                 = Join-Path $cacheRoot 'torch'
    TEMP                       = $tempRoot
    TMP                        = $tempRoot
    TMPDIR                     = $tempRoot
    GRADIO_TEMP_DIR            = Join-Path $tempRoot 'gradio'
}

foreach ($entry in $storagePaths.GetEnumerator()) {
    New-Item -ItemType Directory -Path $entry.Value -Force -ErrorAction Stop | Out-Null
    [Environment]::SetEnvironmentVariable($entry.Key, $entry.Value, 'Process')
}

$env:POETRY_VIRTUALENVS_IN_PROJECT = 'true'
$env:PIP_REQUIRE_VIRTUALENV = 'true'
$env:POETRY_KEYRING_ENABLED = 'false'
$env:PYTHONPYCACHEPREFIX = Join-Path $cacheRoot 'pycache'
if ($StorageOnly) { return }

# Configure storage before creation so even venv bootstrap uses project temp space.
if (-not (Test-Path -LiteralPath $venvPath)) {
    throw 'Run .\scripts\Setup-Project.ps1 first to create the Python 3.12 environment on this drive.'
}

$venvPython = Join-Path $venvPath 'Scripts\python.exe'
if (-not (Test-Path -LiteralPath $venvPython)) {
    throw "The environment at $venvPath is incomplete. Its Python executable is missing."
}
& $venvPython -c "import sys; sys.exit(0 if sys.version_info[:2] == (3, 12) else 1)"
if ($LASTEXITCODE -ne 0) {
    throw 'The project requires Python 3.12. Preserve the old environment and run scripts\Setup-Project.ps1.'
}

$activatePath = Join-Path $venvPath 'Scripts\Activate.ps1'
if (-not (Test-Path -LiteralPath $activatePath)) {
    throw "The environment at $venvPath is incomplete. Its activation script is missing."
}

# Persist pip's cache location for direct .venv\Scripts\python.exe invocations too.
@"
[global]
cache-dir = $($storagePaths.PIP_CACHE_DIR)
require-virtualenv = true
"@ | Set-Content -LiteralPath (Join-Path $venvPath 'pip.ini') -Encoding ASCII -ErrorAction Stop

. $activatePath

Write-Host "Python environment: $venvPath"
Write-Host "Project caches:    $cacheRoot"
Write-Host "Temporary files:   $tempRoot"
