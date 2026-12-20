#requires -Version 5.1
# Exercise the two standalone PowerShell scripts in separate directories
# against disposable copies of verified game files.
# Optionally pass -PreviousPackage with the directory of both prior release scripts.
[CmdletBinding()]
param([string]$PreviousPackage)

Set-StrictMode -Version 3.0
$ErrorActionPreference = 'Stop'
if ($PreviousPackage) { $PreviousPackage = (Resolve-Path -LiteralPath $PreviousPackage).ProviderPath }
$package = Split-Path -Parent $PSScriptRoot
$files = (Get-Content -LiteralPath (Join-Path $package 'patch.json') -Raw | ConvertFrom-Json).files
$required = 'riseofnations.exe','d3dgl.dll','Data/optionswin.xml','shaders/ps_global.hlsl','shaders/ps_fxaa.hlsl'
if (Compare-Object -ReferenceObject $required -DifferenceObject $files.path -CaseSensitive) {
    throw 'Unexpected patch manifest.'
}
$tempParent = (Resolve-Path -LiteralPath ([IO.Path]::GetTempPath())).ProviderPath.TrimEnd('\')
# Leave room for the installer's staging names under long sandbox temp paths.
$temp = Join-Path $tempParent ('RoN-' + [Guid]::NewGuid().ToString('N').Substring(0,16))
$game = Join-Path $temp ([char]0x00E9 + '\Rise of Nations')
$patch = Join-Path $game 'UIScale'
$backups = Join-Path $patch 'original'
$install = Join-Path $temp 'setup\Install.ps1'
$remove = Join-Path $temp 'removal\Uninstall.ps1'
$localRemove = Join-Path $patch 'Uninstall.ps1'
$notes = Join-Path $game 'notes.txt'

function Get-FileDigest([string]$Path) {
    if ([IO.File]::Exists($Path)) { (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash }
    else { 'missing' }
}

function Get-FixtureDigests {
    Get-FileDigest $notes
    Get-FileDigest $localRemove
    foreach ($file in $files) {
        Get-FileDigest (Join-Path $game $file.path)
        Get-FileDigest (Join-Path $backups $file.path)
    }
}

function Assert-Fixture([string]$Mode) {
    foreach ($file in $files) {
        $expected = $file.original
        if ($Mode -eq 'HD' -and $null -ne $file.hd) { $expected = $file.hd.patched }
        elseif ($Mode -ne 'Original') { $expected = $file.patched }
        if ((Get-FileDigest (Join-Path $game $file.path)) -ne $expected) {
            throw "Unexpected $Mode contents in $($file.path)."
        }
        $backup = Get-FileDigest (Join-Path $backups $file.path)
        if ($backup -ne $file.original -and ($backup -ne 'missing' -or $expected -ne $file.original)) {
            throw "Invalid $Mode backup for $($file.path)."
        }
    }
    if ($Mode -ne 'Original' -and (Get-FileDigest $localRemove) -ne (Get-FileDigest $remove)) {
        throw 'The standalone uninstaller was not installed correctly.'
    }
    if ((Get-Content -LiteralPath $notes -Raw) -ne 'keep this file') {
        throw 'Unrelated game data changed.'
    }
    if ([IO.Directory]::Exists($patch)) {
        $originalExe = Join-Path $backups 'riseofnations.exe'
        foreach ($exe in (Get-ChildItem -LiteralPath $patch -Filter '*.exe' -Recurse -File)) {
            if ($exe.FullName -ne $originalExe) { throw 'The installer deployed an unexpected executable.' }
        }
    }
}

function Invoke-SetupTest([string]$Mode, [string]$Reject, [switch]$Standalone) {
    $scriptPath = $install
    $options = @{ GamePath = $game; Quiet = $true }
    if ($Mode -eq 'Original') {
        $scriptPath = if ($Standalone) { $remove } else { $localRemove }
    } elseif ($Mode -eq 'ScaleOnly') {
        $options.ScaleOnly = $true
    }
    if (-not [IO.File]::Exists($scriptPath)) { throw "Missing test script $scriptPath." }
    if ($Reject) { $before = (Get-FixtureDigests) -join ',' }
    $failure = $null
    try { & $scriptPath @options } catch { $failure = $_.Exception.Message }
    if ($Reject) {
        if (!$failure) { throw "Unexpected success for $Reject." }
        if (((Get-FixtureDigests) -join ',') -ne $before) { throw "Files changed after $Reject." }
        Write-Host "Safely refused $Reject."
    } else {
        if ($failure) { throw "$Mode mode failed. $failure" }
        Assert-Fixture $Mode
        Write-Host "$Mode files verified."
    }
}

function Test-SetupPrompts {
    # Keep every interactive choice in this fixture. Even a changed prompt
    # must never accidentally target the real installation.
    $answers = [Collections.Generic.Queue[string]]::new()
    foreach ($reply in ('', '1', '2', 'n', 'y')) { $answers.Enqueue($reply) }
    function Read-Host([string]$Prompt) { return $answers.Dequeue() }
    & $install -GamePath $game 6>$null
    Assert-Fixture Original
    & $install -GamePath $game 6>$null
    Assert-Fixture HD
    & $install -GamePath $game 6>$null
    Assert-Fixture ScaleOnly
    & $localRemove -GamePath $game 6>$null
    Assert-Fixture ScaleOnly
    & $localRemove -GamePath $game 6>$null
    Assert-Fixture Original
    if ($answers.Count) { throw 'Setup skipped a prompt.' }
    Write-Host 'Menu choices, cancellation and restore confirmation passed.'
}

function Test-PreviousPackage {
    $oldInstall = Join-Path $PreviousPackage 'Install.ps1'
    $oldRemove = Join-Path $PreviousPackage 'Uninstall.ps1'
    $installerHash = Get-FileDigest $oldInstall
    $uninstallerHash = Get-FileDigest $oldRemove
    if ($installerHash -eq 'D23E48F87952BB54FC284BD5F9792408E3183AFD8EC22E37E69FC731CE81BEC5' -and
        $uninstallerHash -eq '698931081F6093FE87E9B5308B12EF049A4249627B9989FE1594CDB9B5111EA8') {
        $version = 'v1.0.0'
    } elseif ($installerHash -eq '18CE7127BA7DC051EE8891785C7ED95AD323C469FFE59F0DE3BD2CAA4672BFA0' -and
              $uninstallerHash -eq '0F659137D15A66B2C4BA2A401B1AE0BE8ACB2752A4D91CC8E1005AB7C2A6AD91') {
        $version = 'v1.0.1'
    } elseif ($installerHash -eq '4C299E3E14A0A852FCFA6033AD69467A1C0B8E6C7B328FB4B4D043615A6B21D5' -and
              $uninstallerHash -eq 'C1B91F3FAA09111DA920D00B9B8ACBC6C2B570DEE65F693AFBBD91BE3D2EDEE0') {
        $version = 'v1.0.2'
    } elseif ($installerHash -eq '180B4DEE36259C9239562AD3111B5B00146ED4853EB4D444EFCFC3C03A98E53E' -and
              $uninstallerHash -eq '670ACEB0CD1FB6D07597B096F0E077E0C7CDE6A7406409989A89B1D95E863BC7') {
        $version = 'v1.0.3'
    } elseif ($installerHash -eq 'F291F0F2C14E55FCF4E8DE80D4C0B875CBD842FF7C82790ADA5C3B37B267E694' -and
              $uninstallerHash -eq '19DB133303FB5F1B4722EE24BFB7203007ED5E45DC2E5DDA978F6BC25AFDE1D1') {
        $version = 'v1.0.4'
    } elseif ($installerHash -eq '4F98684311E1003B2208C2B5AB06A71DD766F1F73E408A3FAFA997B4DAB9FF4B' -and
              $uninstallerHash -eq '2F8F93B267A47FD1A263B30274EE9EC682E96708206A20C305B0AF7F9EE4A46B') {
        $version = 'Shoreline build'
    } elseif ($installerHash -eq '9C3059C6B512E25CD2413AA1BF8C72C1D0271E596543A5E3E0DEE47CD7FA660A' -and
              $uninstallerHash -eq '58068D2766AC6523C8DC5D23E053465393FD3D2A659C499EC05F3BB7F7E3E5A9') {
        $version = 'v1.0.5'
    } else {
        throw 'Expected matching scripts from v1.0.0 through v1.0.5 or the shoreline build in -PreviousPackage.'
    }
    foreach ($mode in 'HD', 'ScaleOnly') {
        Assert-Fixture Original
        [IO.File]::Move($localRemove, (Join-Path $temp "before-$mode.bin"))
        & $oldInstall -GamePath $game -Quiet -ScaleOnly:($mode -eq 'ScaleOnly')
        if ((Get-FileDigest $localRemove) -ne (Get-FileDigest $oldRemove)) {
            throw "Missing $version uninstaller for $mode."
        }

        # Prevent the last replacement. Invoke-SetupTest compares the old script,
        # all game files and every backup with their pre-upgrade digests.
        $held = [IO.File]::OpenRead($localRemove)
        try { Invoke-SetupTest $mode "locked $version uninstaller ($mode)" } finally { $held.Dispose() }
        Invoke-SetupTest $mode
        Invoke-SetupTest Original
        Write-Host "$version $mode upgrade, rollback and local restore passed."
    }
}

if (Test-Path -LiteralPath $temp) { throw 'Test directory already exists.' }
[void][IO.Directory]::CreateDirectory($temp)
Push-Location -LiteralPath $temp
try {
    foreach ($scriptPath in ($install, $remove)) {
        [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($scriptPath))
        [IO.File]::Copy((Join-Path $package ([IO.Path]::GetFileName($scriptPath))),$scriptPath)
    }
    foreach ($file in $files) {
        $source = Join-Path (Join-Path $package 'original') $file.path
        if (-not [IO.File]::Exists($source)) { $source = Join-Path (Split-Path -Parent $package) $file.path }
        if ((Get-FileDigest $source) -ne $file.original) { throw "Need verified original $($file.path)." }
        $target = Join-Path $game $file.path
        [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($target))
        [IO.File]::Copy($source, $target)
    }
    [IO.File]::WriteAllText($notes, 'keep this file')
    Assert-Fixture Original
    Invoke-SetupTest ScaleOnly
    Invoke-SetupTest Original
    Invoke-SetupTest HD
    Invoke-SetupTest HD
    [IO.File]::Move($localRemove,(Join-Path $temp 'removed-hd.bin'))
    Invoke-SetupTest HD
    [IO.File]::WriteAllText($localRemove, 'unrelated tool')
    Invoke-SetupTest ScaleOnly 'unrelated Uninstall.ps1'
    [IO.File]::Move($localRemove,(Join-Path $temp 'unrelated.bin'))
    Invoke-SetupTest HD
    Invoke-SetupTest ScaleOnly
    [IO.File]::Move($localRemove,(Join-Path $temp 'removed-scale.bin'))
    Invoke-SetupTest ScaleOnly
    Write-Host 'Missing uninstaller repaired in both modes.'
    Invoke-SetupTest HD

    # Keep the final shader readable but deny replacement to exercise recovery.
    $shader = Join-Path $game 'shaders\ps_fxaa.hlsl'
    $lock = [IO.File]::OpenRead($shader)
    try { Invoke-SetupTest Original 'locked shader' } finally { $lock.Dispose() }
    $saved = [IO.File]::ReadAllBytes($shader)
    [IO.File]::WriteAllText($shader, 'local modification')
    Invoke-SetupTest ScaleOnly 'unknown game hash on install'
    Invoke-SetupTest Original 'unknown game hash on uninstall'
    [IO.File]::WriteAllBytes($shader, $saved)

    $backup = Join-Path $backups 'shaders\ps_fxaa.hlsl'
    $savedBackup = Join-Path $temp 'saved-backup.hlsl'
    [IO.File]::Move($backup, $savedBackup)
    Invoke-SetupTest Original 'missing backup'
    [IO.File]::WriteAllText($backup, 'broken backup')
    Invoke-SetupTest Original 'corrupt backup'
    Invoke-SetupTest HD 'corrupt backup on reinstall'
    [IO.File]::Copy($savedBackup, $backup, $true)

    Invoke-SetupTest Original
    Invoke-SetupTest Original -Standalone
    Invoke-SetupTest ScaleOnly
    Invoke-SetupTest Original

    # The downloaded uninstaller also works if only the backups remain.
    Invoke-SetupTest HD
    [IO.File]::Move($localRemove,(Join-Path $temp 'tool-copy.bin'))
    Invoke-SetupTest Original -Standalone
    Test-SetupPrompts
    if ($PreviousPackage) { Test-PreviousPackage }
    if (Get-ChildItem -LiteralPath $game -Recurse -File | Where-Object { $_.Extension -in '.tmp','.undo' }) {
        throw 'Unexpected staging or rollback files left behind.'
    }
    Write-Host 'Installer integration tests passed.'
} finally {
    Pop-Location
    $resolved = (Resolve-Path -LiteralPath $temp).ProviderPath
    if ($resolved -ne $temp -or [IO.Path]::GetDirectoryName($resolved) -ne $tempParent -or
        ([IO.File]::GetAttributes($resolved) -band [IO.FileAttributes]::ReparsePoint)) {
        throw "Refusing cleanup of unexpected test directory $resolved."
    }
    Remove-Item -LiteralPath $resolved -Recurse -Force
}
