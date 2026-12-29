<#
.SYNOPSIS
    Install the Bloodnizer skill into one or more AI coding agents on Windows.
.EXAMPLE
    .\scripts\install.ps1 -Target all
    .\scripts\install.ps1 -Target antigravity,claude,cursor
    .\scripts\install.ps1 -Target project
#>
param(
    [ValidateSet("all", "claude", "cursor", "codex", "antigravity", "opencode", "project")]
    [string[]]$Target = @("all")
)

$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $PSScriptRoot
$SkillSrc = Join-Path $RepoRoot "skills\bloodnizer"

if (-not (Test-Path (Join-Path $SkillSrc "SKILL.md"))) {
    throw "Could not locate SKILL.md at $SkillSrc"
}

function Install-SkillTo {
    param([string]$Destination)
    $parent = Split-Path -Parent $Destination
    if (-not (Test-Path $parent)) {
        New-Item -ItemType Directory -Force -Path $parent | Out-Null
    }
    if (Test-Path $Destination) {
        Remove-Item -Recurse -Force $Destination
    }
    Copy-Item -Recurse -Force $SkillSrc $Destination
    Write-Host "Installed bloodnizer -> $Destination"
}

$HomeDir = $env:USERPROFILE

foreach ($t in $Target) {
    switch ($t) {
        "claude"      { Install-SkillTo (Join-Path $HomeDir ".claude\skills\bloodnizer") }
        "cursor"      { Install-SkillTo (Join-Path $HomeDir ".cursor\skills\bloodnizer") }
        "codex"       { Install-SkillTo (Join-Path $HomeDir ".agents\skills\bloodnizer") }
        "antigravity" { Install-SkillTo (Join-Path $HomeDir ".gemini\config\skills\bloodnizer") }
        "opencode"    { Install-SkillTo (Join-Path $HomeDir ".config\opencode\skills\bloodnizer") }
        "project"     { Install-SkillTo (Join-Path (Get-Location) ".agents\skills\bloodnizer") }
        "all" {
            Install-SkillTo (Join-Path $HomeDir ".agents\skills\bloodnizer")
            if (Test-Path (Join-Path $HomeDir ".claude"))          { Install-SkillTo (Join-Path $HomeDir ".claude\skills\bloodnizer") }
            if (Test-Path (Join-Path $HomeDir ".cursor"))          { Install-SkillTo (Join-Path $HomeDir ".cursor\skills\bloodnizer") }
            if (Test-Path (Join-Path $HomeDir ".gemini"))          { Install-SkillTo (Join-Path $HomeDir ".gemini\config\skills\bloodnizer") }
            if (Test-Path (Join-Path $HomeDir ".config\opencode")) { Install-SkillTo (Join-Path $HomeDir ".config\opencode\skills\bloodnizer") }
        }
    }
}
