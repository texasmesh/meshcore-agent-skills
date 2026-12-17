[CmdletBinding()]
param(
    [Parameter(Mandatory = $false)]
    [ValidateSet("antigravity-plugin", "antigravity-skills", "claude", "codex", "gemini-cli", "cursor", "project", "all")]
    [string]$Target = "antigravity-plugin",

    [ValidateSet("copy", "link")]
    [string]$Mode = "copy",

    [string[]]$Skill,
    [string]$Dest,
    [switch]$Force,
    [switch]$DryRun,
    [switch]$Uninstall
)

$ErrorActionPreference = "Stop"
$scriptPath = Join-Path $PSScriptRoot "install.py"
$argsList = @($scriptPath, "--target", $Target, "--mode", $Mode)

if ($Skill) {
    foreach ($s in $Skill) { $argsList += @("--skill", $s) }
}
if ($Dest) { $argsList += @("--dest", $Dest) }
if ($Force) { $argsList += "--force" }
if ($DryRun) { $argsList += "--dry-run" }
if ($Uninstall) { $argsList += "--uninstall" }

$pythonCmd = Get-Command python -ErrorAction SilentlyContinue
if (-not $pythonCmd) { $pythonCmd = Get-Command python3 -ErrorAction SilentlyContinue }
if (-not $pythonCmd) {
    throw "Python 3 is required to run install.ps1."
}

& $pythonCmd.Source @argsList
exit $LASTEXITCODE
