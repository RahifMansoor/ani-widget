$ErrorActionPreference = 'Stop'
$appDir = Join-Path $env:LOCALAPPDATA 'AniWidget'
$configPath = Join-Path $appDir 'installation.json'
if (-not (Test-Path -LiteralPath $configPath)) {
    throw 'Run Install.cmd first. See README.md for required programs.'
}
$config = Get-Content -LiteralPath $configPath -Raw | ConvertFrom-Json
$scriptPath = Join-Path $appDir 'widget.py'
if (-not (Test-Path -LiteralPath $config.pythonw)) { throw 'Python moved or was removed. Run Install.cmd again.' }
Start-Process -FilePath $config.pythonw -ArgumentList ('"' + $scriptPath + '"') -WorkingDirectory $appDir -WindowStyle Hidden
