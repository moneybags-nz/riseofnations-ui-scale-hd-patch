# Building and testing

Players only need [Install.ps1](Install.ps1). These instructions cover regenerating the patch and checking changes on Windows.

## Prepare the source

Use a working copy of the repository named `UIScale` directly inside the Rise of Nations game directory, alongside `riseofnations.exe`. If the patch is already installed, keep the existing `UIScale\original` backups. Use a separate development copy if you want to keep your installation untouched.

The generator accepts the five original files from the parent directory or verified copies under `original\` in the checkout. It checks each file against the SHA-256 hashes for Steam build **14787288**. The shader test also needs the game’s shader include files.

| Game file | Purpose |
| --- | --- |
| `riseofnations.exe` | Menus, input, camera dimensions, Diplomacy, labels and counters |
| `d3dgl.dll` | Rendering scale, fonts, HUD backgrounds and bloom |
| `Data/optionswin.xml` | Graphics settings dropdown |
| `shaders/ps_global.hlsl` | World texture detail |
| `shaders/ps_fxaa.hlsl` | Edge smoothing and detail filtering |

## Rebuild

From the checkout root, use Python 3.12 and PowerShell. The development dependencies are pinned to the versions used for testing.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe src/build.py
.\src\build_installer.ps1
```

[build.py](src/build.py) reads verified inputs and writes the patch blocks and hashes to `patch.json`. [build_installer.ps1](src/build_installer.ps1) uses that manifest, the [setup template](src/setup.template.ps1) and [Steam detection](src/steam_paths.ps1) to generate both scripts. The installer embeds the uninstaller as plain text. Keep their original line endings so the embedded and standalone scripts have the same hash.

## Run the checks

```powershell
.\.venv\Scripts\python.exe src/test_menu.py
.\.venv\Scripts\python.exe src/test_scale.py
.\.venv\Scripts\python.exe src/test_counters.py
.\.venv\Scripts\python.exe src/test_shaders.py
.\src\test_installer.ps1
```

- The x86 tests run the patched code in memory at two load addresses. They check menus, saved settings, scale limits, input, camera width, Diplomacy, labels, glyphs, resource counters and the sequence of bloom viewports.
- The shader tests compile original and patched pixel shaders with the Windows Direct3D compiler and check that HUD shader bytecode stays unchanged.
- The PowerShell tests use temporary copies of verified game files. They exercise both modes, repair and removal, interactive choices, cancellation, backup verification and rollback after a file is locked.

Before publishing, review the generated scripts and manifest. Keep game executables, DLLs and the entire `original\` directory out of commits.
