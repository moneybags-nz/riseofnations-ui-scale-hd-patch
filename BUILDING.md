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
.\.venv\Scripts\python.exe src/test_startup.py
.\.venv\Scripts\python.exe src/test_menu.py
.\.venv\Scripts\python.exe src/test_scale.py
.\.venv\Scripts\python.exe src/test_counters.py
.\.venv\Scripts\python.exe src/test_shaders.py
.\src\test_installer.ps1
```

- The startup test checks the large address flag and exercises both modes at three load addresses, including missing Windows API lookups and a failed initialization call. For a live check, launch from Steam, click Play in the launcher and wait for the main menu. Exit using the menu and repeat.
- The x86 tests check menus, saved settings, scale limits, input, camera width, building size, Diplomacy, labels, glyphs, resource counters and the sequence of bloom viewports. The scale test also places the game, renderer and simulated rendering buffers above 2 GiB to exercise pointers with the high bit set.
- The shader tests compile original and patched pixel shaders with the Windows Direct3D compiler. They compare HD filtering with and without the bison lighting correction and check that HUD shader bytecode stays unchanged.

  For a visual check in HD mode, keep a herd of bison in view as the animals turn and pass each other. Watch for a sudden dark patch switching from one animal to another. The light should still change naturally with their orientation. The correction in `src/bison.hlsl` checks the dim material and three texels of the original 64 × 64 coat texture. Custom textures may skip the correction.
- The PowerShell tests use temporary copies of verified game files. They exercise both modes, repair and removal, interactive choices, cancellation, backup verification and rollback after a file is locked.

To test an upgrade, put the matching installer and uninstaller from one [previous release](https://github.com/moneybags-nz/riseofnations-ui-scale-hd-patch/releases) in a separate folder. Versions v1.0.0 through v1.0.5 are supported. Run `.\src\test_installer.ps1 -PreviousPackage 'C:\path\to\v1.0.5'`. The test verifies both checksums, upgrades each mode and checks that a locked uninstaller leaves the old installation intact.

To check building depth, view a tall temple or Senate with moving water behind the roof. Compare the same zoom level at 100% and 150% UI scale. The roof should hide the waves in both views. The sprite multiplier uses the logical width divided by the camera reference width. Scaling the sprite to display pixels then restores its alignment with the 3D depth mesh.

## Terrain uploads

For the final terrain layer with vertex format `0x02010005`, both creation sites now select the game's existing [UpdateSubresource](https://learn.microsoft.com/en-us/windows/win32/api/d3d11/nf-d3d11-id3d11devicecontext-updatesubresource) path. This avoids the `Map(WRITE_DISCARD)` call where the render thread stalled during play. The CPU copy uses the same 16-byte-aligned size as the GPU buffer, including when only part of its capacity is visible.

`test_scale.py` checks the creation flags, buffer sizes, growth and upload call for the affected stream and two controls in each mode. In a saved battle, pan between land and sea, zoom in and out, then return to previously visited areas. Check for missing terrain, stutter or a freeze over a longer session. A short run can verify that the new path is active but cannot rule out intermittent driver stalls.

## Other checks

To check the minimap, start an Ancient Age game as the Aztecs with 150% UI scale. Pan over bright grass and water with some unexplored areas remaining on the map. Look along the upper-right and lower-left edges for dots that change colour as the camera moves. Check that the white camera outline, unit markers and decorative trim stay visible. The patch puts a black diamond beneath the frame using the same interface batch. The scale test checks its coverage and verifies that the original frame draw is preserved.

To check text clipping in the game, set the UI scale to 150% at 2560 × 1440. In **Conquer the World Campaigns**, select **The Entire World** and check that the map description wraps normally. Click **New Campaign**, then hover over a nation. Check that the last line of each bonus is visible and the scrolling list stays inside its frame.

Before publishing, review the generated scripts and manifest. Keep game executables, DLLs and the entire `original\` directory out of commits.

## Steam startup

In both modes, `prepare_startup` makes one [Windows random number request](https://learn.microsoft.com/en-us/windows/win32/api/bcrypt/nf-bcrypt-bcryptgenrandom) before the game starts its multiplayer and Steam components. The game discards the result. This initializes the provider on the main thread, avoiding a [startup deadlock reported for this build](https://steamcommunity.com/app/287450/discussions/1/572679173080008289/). The launcher, Steam client, overlay and multiplayer libraries remain unchanged.
