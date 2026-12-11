param([switch]$InstallDependencies, [switch]$CheckOnly, [switch]$NoShortcuts)
$ErrorActionPreference = 'Stop'
$repoDir = Split-Path $PSScriptRoot -Parent
$appDir = Join-Path $env:LOCALAPPDATA 'AniWidget'

if ($InstallDependencies) {
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) { throw 'Install Windows App Installer (winget) first.' }
    foreach ($id in @('Python.Python.3.13', 'Git.Git', 'junegunn.fzf', 'shinchiro.mpv')) {
        & winget install --id $id --exact --source winget --accept-source-agreements --accept-package-agreements
        if ($LASTEXITCODE -notin @(0, -1978335189)) { Write-Warning "Check winget result for $id." }
    }
    $env:PATH = [Environment]::GetEnvironmentVariable('PATH', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('PATH', 'User')
}

$python = $null
foreach ($candidate in @('py', 'python')) {
    if (Get-Command $candidate -ErrorAction SilentlyContinue) {
        $arguments = if ($candidate -eq 'py') { @('-3', '-c') } else { @('-c') }
        $result = & $candidate @arguments 'import sys,tkinter; assert sys.version_info >= (3,12); print(sys.executable)' 2>$null
        if ($LASTEXITCODE -eq 0) { $python = [string]($result | Select-Object -Last 1); break }
    }
}
if (-not $python) { throw 'Python 3.12+ with tkinter is required. Install Python from python.org or rerun Install.cmd -InstallDependencies.' }
$pythonw = Join-Path (Split-Path $python -Parent) 'pythonw.exe'
if (-not (Test-Path -LiteralPath $pythonw)) { throw 'pythonw.exe is missing from this Python installation.' }

$runtimeCheck = @'
import sys, pathlib, shutil
sys.path.insert(0,sys.argv[1])
import widget
missing=[]
if not pathlib.Path(widget.BASH).is_file(): missing.append('Git for Windows')
if not pathlib.Path(widget.MPV).is_file(): missing.append('mpv')
if not (shutil.which('fzf') or (widget.PROGRAM_FILES/'fzf/bin/fzf.exe').is_file()): missing.append('fzf')
if missing: raise SystemExit('Missing: '+', '.join(missing))
print('Python, Git Bash, mpv and fzf found.')
'@
& $python -c $runtimeCheck $repoDir
if ($LASTEXITCODE -ne 0) { throw 'Dependencies are missing. See README.md or run Install.cmd -InstallDependencies.' }
if ($CheckOnly) { Write-Output 'Dependency check passed. No installation changes made.'; exit 0 }

New-Item -ItemType Directory -Path $appDir -Force | Out-Null
foreach ($name in @('widget.py','cache_episode.py','rs_bridge.py','rs_player.py','playback-settings.lua','watch-history.lua','watch_history.py','player-diagnostics.lua','PlayerAdapter.cs','LICENSE')) {
    Copy-Item -LiteralPath (Join-Path $repoDir $name) -Destination (Join-Path $appDir $name) -Force
}
$aniText = [IO.File]::ReadAllText((Join-Path $repoDir 'ani-cli')).Replace("`r`n", "`n")
[IO.File]::WriteAllText((Join-Path $appDir 'ani-cli'), $aniText, [Text.UTF8Encoding]::new($false))

# Keep generated executables out of the source repository. Verify the pinned backend.
$asset = 'ani-cli-rs-0.12.0-x86_64-pc-windows-msvc.zip'
$expectedHash = 'cb6b5b8a43a963dcfd00ac8e9c407281240581dc18f2826883e703bf045c3b6e'
$tempDir = Join-Path ([IO.Path]::GetTempPath()) ('ani-widget-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $tempDir | Out-Null
try {
    $archive = Join-Path $tempDir $asset
    Invoke-WebRequest -UseBasicParsing -Uri ('https://github.com/vorlie/ani-cli-rs/releases/download/0.12.0/' + $asset) -OutFile $archive
    if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash.ToLowerInvariant() -ne $expectedHash) { throw 'Backend checksum mismatch. Installation stopped.' }
    Expand-Archive -LiteralPath $archive -DestinationPath (Join-Path $tempDir 'backend')
    Copy-Item -LiteralPath (Join-Path $tempDir 'backend\ani-cli-rs.exe') -Destination $appDir -Force
    Copy-Item -LiteralPath (Join-Path $tempDir 'backend\LICENSE') -Destination (Join-Path $appDir 'ani-cli-rs-LICENSE') -Force
} finally {
    # This exact directory was created above under the OS temporary directory.
    $resolved = [IO.Path]::GetFullPath($tempDir)
    $tempRoot = [IO.Path]::GetFullPath([IO.Path]::GetTempPath()).TrimEnd('\') + '\'
    if ($resolved.StartsWith($tempRoot, [StringComparison]::OrdinalIgnoreCase) -and (Split-Path $resolved -Leaf) -like 'ani-widget-*') {
        Remove-Item -LiteralPath $resolved -Recurse -Force
    }
}

$compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (-not (Test-Path -LiteralPath $compiler)) { $compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework\v4.0.30319\csc.exe' }
$build = @'
import subprocess,sys,pathlib
root=pathlib.Path(sys.argv[2])
subprocess.run([sys.argv[1],'/nologo','/target:exe','/out:'+str(root/'rs-player.exe'),str(root/'PlayerAdapter.cs')],check=True)
'@
& $python -c $build $compiler $appDir
if ($LASTEXITCODE -ne 0) { throw 'Player adapter compilation failed.' }
@{ pythonw = $pythonw; installedAt = (Get-Date).ToString('o') } | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $appDir 'installation.json') -Encoding UTF8
if (-not $NoShortcuts) {
 $shell = New-Object -ComObject WScript.Shell
 foreach ($target in @((Join-Path ([Environment]::GetFolderPath('Desktop')) 'Ani Widget.lnk'), (Join-Path ([Environment]::GetFolderPath('StartMenu')) 'Programs\Ani Widget.lnk'))) {
    $link = $shell.CreateShortcut($target)
    $link.TargetPath = $pythonw
    $link.Arguments = '"' + (Join-Path $appDir 'widget.py') + '"'
    $link.WorkingDirectory = $appDir
    $link.Description = 'Anime launcher and mpv playback controls'
    if ($target -eq (Join-Path ([Environment]::GetFolderPath('Desktop')) 'Ani Widget.lnk')) { $link.Hotkey = 'CTRL+ALT+A' }
    $link.Save()
 }
}
Write-Output 'Installed. Use the desktop shortcut, Ctrl+Alt+A, or Launch.cmd.'
