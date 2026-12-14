# 🏛️ Rise of Nations: Extended Edition — UI Scale & HD Patch

Make the interface easier to read on high-resolution displays without changing the camera’s view of the map. This unofficial patch adds **UI Scale** to **Options → Graphics** and lets you choose whether to enable sharper text and world rendering.

**Windows · Steam build 14787288 · Windows PowerShell 5.1 or PowerShell 7**

[📥 Download Install.ps1](https://github.com/moneybags-nz/riseofnations-ui-scale-hd-patch/releases/latest/download/Install.ps1) · [📦 Download ZIP](https://github.com/moneybags-nz/riseofnations-ui-scale-hd-patch/archive/refs/heads/main.zip) · [↩️ Uninstall instructions](#uninstall)

## Install

1. Close Rise of Nations. Download **Install.ps1** or extract the ZIP. The installer contains everything needed to apply the patch.
2. Open PowerShell in the folder containing the script and run `.\Install.ps1`.
3. Check the detected Steam folder and choose a mode from the table below. Press Enter without a selection to cancel.
4. Start the game, open **Options → Graphics → UI Scale**, select a percentage and click **OK**. The dropdown sits below **Highlight units behind structures**.

| Choice | What changes |
| --- | --- |
| **1 · UI scaling + HD** | Adjustable interface size, sharper text, clearer resource counters and extra detail in the game world. |
| **2 · UI scaling only** | The same scaling and layout fixes with the original fonts and world rendering. |

Run the installer again to switch modes or replace a missing uninstaller. **Keep the game’s `UIScale\original` folder.** It holds the verified originals needed to restore the game.

The scripts are unsigned and leave your PowerShell security settings unchanged. Review the [installer source](Install.ps1) before running it. If your device restricts scripts, follow its PowerShell policy.

## Choose a scale

The menu offers **100%, 125%, 150%, 175% and 200%**. It only shows sizes that leave at least 1024 × 720 logical pixels for the interface. At 2560 × 1440, try **150%** first.

| Display resolution | Largest available scale |
| --- | ---: |
| 1366 × 768 | 100% |
| 1600 × 900 | 125% |
| 1920 × 1080 | 150% |
| 2560 × 1440 | 200% |
| 3840 × 2160 | 200% |

After changing the display resolution, reopen Graphics to refresh the list. Choose **100%** to restore the original interface size. The game saves your choice in the `UI Scale` entry of `%APPDATA%\Microsoft Games\Rise of Nations\rise2.ini`.

## What the patch changes

- 🖱️ **Interface and mouse input.** Menus, the HUD, labels, Diplomacy and Negotiations scale together. Click positions follow the interface. The map retains its original field of view.
- ✨ **HUD and effects.** Both modes address seams between interface tiles, clipped notices and the resource panel background. Bloom stays aligned with building previews and world highlights.
- 🔤 **HD text.** The game draws larger glyphs and uses a scalable bold font for resource totals and income. The population and city counters retain their original artwork.
- 🌍 **HD world.** The shaders preserve more texture detail at a distance and increase local contrast when zoomed in. Enabling **Anti-Aliasing** adds a longer FXAA edge search and a mild detail filter before the HUD is drawn.

The HD mode uses the game’s existing artwork and models. It can increase GPU and memory use. The new scale label is in English. Multiplayer compatibility is untested.

## Uninstall

1. Close the game and open PowerShell in the game’s `UIScale` folder.
2. Run `.\Uninstall.ps1` and confirm with **Y**.

The installer puts [Uninstall.ps1](https://github.com/moneybags-nz/riseofnations-ui-scale-hd-patch/releases/latest/download/Uninstall.ps1) there automatically. It restores the original game files and keeps your saves, preferences, backups and scripts. If the script is missing, download it separately or run setup again.

## Check an installation

Use `-Status` to check the current files without changing them. If Steam detection selects the wrong folder, use `-GamePath` with the directory containing `riseofnations.exe`.

```powershell
.\Install.ps1 -Status
.\Install.ps1 -GamePath 'D:\SteamLibrary\steamapps\common\Rise of Nations'
```

For unattended use, supply both `-Quiet` and `-GamePath`. Quiet installation defaults to HD. Add `-ScaleOnly` for scaling alone. The uninstaller also accepts `-GamePath`, `-Status` and `-Quiet`. Quiet mode skips confirmation.

The scripts check SHA-256 hashes before replacing files. They stop if the build is unsupported, a mod has changed a target file or a required backup is missing or damaged. A Steam update or file verification can undo the patch. Check the installed version and keep your original backups.

## Development

The repository includes the [patch data](patch.json), [source and tests](src/) and two ready-to-run PowerShell scripts. Original game files and backups are excluded. See [Building and testing](BUILDING.md) to reproduce the patch from a supported installation.

The patch code is available under the [MIT License](LICENSE).
