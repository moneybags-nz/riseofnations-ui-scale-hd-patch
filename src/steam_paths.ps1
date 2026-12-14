function Find-RiseGame {
    $folders = @($PSScriptRoot)
    if ([IO.Path]::GetFileName($PSScriptRoot) -eq 'UIScale') {
        $folders += [IO.Path]::GetDirectoryName($PSScriptRoot)
    }
    $machine = 'HKEY_LOCAL_MACHINE\SOFTWARE'
    $app = 'Microsoft\Windows\CurrentVersion\Uninstall\Steam App 287450'
    foreach ($key in ("$machine\$app", "$machine\WOW6432Node\$app")) {
        try { $folders += [Microsoft.Win32.Registry]::GetValue($key, 'InstallLocation', $null) } catch {}
    }
    foreach ($dir in $folders) {
        if ($dir -match '^[A-Za-z]:[\\/]' -and [IO.File]::Exists("$dir\riseofnations.exe")) {
            return [IO.Path]::GetFullPath($dir)
        }
    }

    $roots = @(
        try { [Microsoft.Win32.Registry]::GetValue('HKEY_CURRENT_USER\Software\Valve\Steam', 'SteamPath', $null) } catch {}
        foreach ($key in ("$machine\Valve\Steam", "$machine\WOW6432Node\Valve\Steam")) {
            try { [Microsoft.Win32.Registry]::GetValue($key, 'InstallPath', $null) } catch {}
        }
        "${env:ProgramFiles(x86)}\Steam"
        "$env:ProgramFiles\Steam"
    )
    foreach ($steam in $roots) {
        if (!$steam -or $steam -notmatch '^[A-Za-z]:[\\/]') { continue }
        $libraries = @($steam)
        foreach ($folder in ('steamapps', 'config')) {
            try {
                $vdf = [IO.FileInfo]::new("$steam\$folder\libraryfolders.vdf")
                if (!$vdf.Exists -or $vdf.Length -gt 1MB) { continue }
                foreach ($line in [IO.File]::ReadAllLines($vdf.FullName)) {
                    # Modern Steam uses "path". Older libraries use numbered keys.
                    if ($line -match '^\s*"(?:path|\d+)"\s+"([A-Za-z]:[\\/][^"]*)"') {
                        $libraries += $Matches[1].Replace('\\','\')
                    }
                }
            } catch { continue }
        }
        foreach ($library in $libraries) {
            $dir = "$library\steamapps\common\Rise of Nations"
            if ([IO.File]::Exists("$dir\riseofnations.exe")) { return [IO.Path]::GetFullPath($dir) }
        }
    }
    return ''
}
