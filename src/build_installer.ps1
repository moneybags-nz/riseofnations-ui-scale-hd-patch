#requires -Version 5.1
# Generate the two standalone scripts from the same transaction code.
[CmdletBinding()]
param()

Set-StrictMode -Version 3
$ErrorActionPreference = 'Stop'
$dest = Split-Path -Parent $PSScriptRoot
$template = [IO.File]::ReadAllText((Join-Path $PSScriptRoot 'setup.template.ps1'))
$paths = [IO.File]::ReadAllText((Join-Path $PSScriptRoot 'steam_paths.ps1'))
$template = $template.Replace('# STEAM PATHS', $paths.TrimEnd())
$manifest = [IO.File]::ReadAllText((Join-Path $dest 'patch.json')) | ConvertFrom-Json
$fullData = $manifest | ConvertTo-Json -Depth 12 -Compress
# Restoring only needs the known hashes, never the binary patch blocks.
foreach ($entry in $manifest.files) {
    foreach ($variant in ($entry, $entry.hd)) {
        if ($null -ne $variant) {
            $variant.PSObject.Properties.Remove('blocks')
            $variant.PSObject.Properties.Remove('size')
        }
    }
}
$restoreData = $manifest | ConvertTo-Json -Depth 12 -Compress

function New-SetupScript([string]$Data, [string]$Mode, [string]$Parameter, [string]$Embedded) {
    $script = $template.Replace('# MODE PARAMETER', $Parameter).Replace('# SETUP MODE', $Mode)
    $literal = $Data.Replace("'", "''")
    $script = $script.Replace('# PATCH DATA', "`$files = (ConvertFrom-Json -InputObject '$literal').files")
    $script = $script.Replace('# RESTORE SCRIPT', $Embedded)
    $script = ($script.TrimEnd() -replace '\r?\n', "`r`n") + "`r`n"
    if ($script -match '[^\x00-\x7f]') { throw 'PowerShell 5.1 builds must be ASCII.' }
    $errors = $null
    [void][Management.Automation.Language.Parser]::ParseInput($script, [ref]$null, [ref]$errors)
    if ($errors) { throw ($errors | Out-String) }
    return $script
}

$restore = New-SetupScript $restoreData '$Action = "Uninstall"' '' ''
if ($restore -match "(?m)^'@") { throw 'Unexpected here-string delimiter in the uninstaller.' }
$embedded = "`$uninstaller = @'`r`n$restore`r`n'@"
$mode = '$Action = if ($ScaleOnly) { "ScaleOnly" } else { "Install" }'
$install = New-SetupScript $fullData $mode '[switch]$ScaleOnly,' $embedded
[IO.File]::WriteAllText((Join-Path $dest 'Uninstall.ps1'), $restore, [Text.Encoding]::ASCII)
[IO.File]::WriteAllText((Join-Path $dest 'Install.ps1'), $install, [Text.Encoding]::ASCII)
Write-Host 'Built standalone Install.ps1 and Uninstall.ps1.'
