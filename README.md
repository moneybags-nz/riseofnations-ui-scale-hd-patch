# 🏛️ Rise of Nations: Extended Edition — UI Scale & HD Patch

![Rise of Nations: Extended Edition — UI Scale & HD Patch](assets/thumbnail.jpg)

Is the **UI too small** on your 1440p or 4K monitor? This unofficial UI scaling patch for **Rise of Nations: Extended Edition** enlarges the HUD, menus and text without lowering the game resolution or changing the map zoom.

Choose a scale from **100% to 200%** in **Options → Graphics → UI Scale**. You can also enable HD text and graphics for sharper resource counters and more detail on the map.

**Compatibility** · Windows · Steam build 14787288 · Windows PowerShell 5.1 or PowerShell 7

[📥 Download Install.ps1](https://github.com/moneybags-nz/riseofnations-ui-scale-hd-patch/releases/latest/download/Install.ps1) · [📦 Download ZIP](https://github.com/moneybags-nz/riseofnations-ui-scale-hd-patch/archive/refs/heads/main.zip) · [🔐 Release notes and checksums](https://github.com/moneybags-nz/riseofnations-ui-scale-hd-patch/releases/latest) · [↩️ Uninstall instructions](#uninstall)

**New in v1.0.6** · Both modes fix the dotted yellow line that could appear along the minimap edges as you moved the camera over bright terrain. A black backing fills tiny gaps between the map and its frame. The camera outline, unit markers and click positions stay in place.

Both modes retain the [Steam startup fix](https://steamcommunity.com/app/287450/discussions/1/572679173080008289/), the **Conquer the World** text fix and support for up to **4 GB of virtual address space** on 64-bit Windows.

**Upgrading from v1.0.0 through v1.0.5?** Close the game and launcher, keep `UIScale\original` in place, then run the new installer. You can upgrade directly without uninstalling first. Your UI scale and saves stay in place.

> [!NOTE]
> I used AI to help create **Rise of Nations: Extended Edition — UI Scale & HD Patch**. Before publishing this repository, I tested the mod extensively in-game.

## Install

1. Close Rise of Nations. Download **Install.ps1** from the latest release. If you prefer the ZIP, extract it first.
2. Open PowerShell in the folder containing `Install.ps1` and run `.\Install.ps1`.
3. Check the detected Steam folder and choose a mode below. Press Enter without a selection to cancel.
4. Start the game and open **Options → Graphics**. Find **UI Scale** below **Highlight units behind structures**, select a percentage and click **OK**.

| Choice | What changes |
| --- | --- |
| **1 · UI scaling + HD** | Adjustable interface size, sharper text, clearer resource counters and extra detail in the game world. |
| **2 · UI scaling only** | The same scaling, layout and terrain fixes with the original fonts and shaders. |

Run the installer again to switch modes or replace a missing uninstaller. **Keep the game’s `UIScale\original` folder.** It holds the verified originals needed to restore the game.

The scripts are unsigned and leave PowerShell settings unchanged. Review the [installer source](Install.ps1) and follow your device’s script policy.

<a name="choose-a-scale"></a>

## UI scaling at 1080p, 1440p and 4K

Try **125% at 1080p**, **150% at 1440p** or **200% at 4K**. At 200% on a 3840 × 2160 display, the interface takes up the same proportion of the screen as it does at 1920 × 1080 with 100% scaling. The game world still renders at 4K.

| Display resolution | Largest available UI scale |
| --- | ---: |
| 1366 × 768 | 100% |
| 1600 × 900 | 125% |
| 1920 × 1080 (1080p) | 150% |
| 2560 × 1080 (ultrawide) | 150% |
| 2560 × 1440 (1440p) | 200% |
| 3440 × 1440 (ultrawide) | 200% |
| 3840 × 2160 (4K UHD) | 200% |

### Why can’t I select 200%?

The game needs room for a 1024 × 720 interface after scaling. At 200%, that requires at least 2048 × 1440 pixels. The dropdown shows only the sizes that fit, in steps of 25 percentage points from 100% to 200%. After changing resolution, reopen Graphics to refresh the list.

### Do I need to edit rise2.ini?

No. Select a size in the Graphics menu and click **OK**. The game saves the `UI Scale` setting in `%APPDATA%\Microsoft Games\Rise of Nations\rise2.ini`. Select **100%** to return to the original interface size.

## What the patch changes

- 🖱️ **Interface and mouse input.** Menus, the HUD, labels, Diplomacy and Negotiations scale together. Mouse clicks stay aligned with the controls.
- ✨ **HUD and effects.** Both modes fix panel seams, clipped notices and the resource panel background. Bloom stays aligned with building previews and world highlights.
- **Shoreline buildings** stay aligned with the map when you enlarge the UI. Waves no longer show through roofs or leave a second building outline.
- **Terrain rendering** uses a different upload method for the terrain layer that stalled during a battle on a Radeon RX 9070 XT. This workaround bypasses the specific call that froze. Long-session testing is still limited.
- **Memory during long games.** The patch enables [Large Address Aware](https://learn.microsoft.com/en-us/windows/win32/memory/memory-limits-for-windows-releases#memory-and-address-space-limits) in `riseofnations.exe`. This gives the renderer more room to create textures without reserving 4 GB of RAM or changing Windows settings.
- 🔤 **HD text.** The game draws larger glyphs and uses a scalable bold font for resource totals and income. The population and city counters retain their original artwork.
- 🌍 **HD world.** The shaders preserve more texture detail at a distance and increase local contrast when zoomed in. Enabling **Anti-Aliasing** adds a longer FXAA edge search and a mild detail filter before the HUD is drawn.
- **Bison lighting in HD.** Bison keep their natural shading as they pass one another. The fix targets the original coat texture and may skip custom textures.

### Can I make the HUD bigger without changing the graphics?

Yes. Choose **2 · UI scaling only** during installation. You can also switch to this mode later to turn off HD rendering while keeping your scale setting. HD uses the game’s existing artwork and models and can increase GPU and memory use.

### Which editions are supported?

The patch supports **Rise of Nations: Extended Edition (RoN:EE)** on **Steam for Windows, build 14787288**. The installer checks the game files and stops on an unsupported build. The new scale label is in English. Multiplayer compatibility is untested.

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

### Why is UI Scale missing after a Steam update?

Steam updates and file verification can replace patched files. Run `.\Install.ps1 -Status` to check them. If the supported originals are back in place, rerun the installer. It checks SHA-256 hashes before replacing files and stops if it finds an unsupported build, a conflicting mod or a missing or damaged backup.

## Development

The repository includes the [patch data](patch.json), [source and tests](src/) and two ready-to-run PowerShell scripts. Original game files and backups are excluded. See [Building and testing](BUILDING.md) to reproduce the patch from a supported installation.

The patch code is available under the [MIT License](LICENSE).
