# Contributing to the UI Scale & HD Patch

You can help by reporting a problem, testing a display setup, improving the [README](README.md) or submitting a fix.

## Report a bug

Search [existing issues](https://github.com/moneybags-nz/riseofnations-ui-scale-hd-patch/issues) first. If you find a match, add any new steps or test results there. Otherwise, [open an issue](https://github.com/moneybags-nz/riseofnations-ui-scale-hd-patch/issues/new) and include what you can from this list.

- Patch version, Steam build and Windows version.
- Patch mode (**UI scaling + HD** or **UI scaling only**), game resolution and UI scale.
- Steps to reproduce the problem, what you expected and what happened instead.
- For a visual issue, screenshots of the same scene at 100% and the affected scale. Keep the map zoom unchanged. For rendering problems, include your GPU and driver version.
- For an installer issue, the exact error and the output of `.\Install.ps1 -Status`. Remove personal details such as your Windows username before posting.

For a feature request, describe what you want to do in the game and where the current interface gets in the way.

## Make a change

Fork the repository and create a branch from `main`. For documentation changes, preview the Markdown and check the links. You can skip the game setup and build.

For code changes, follow [Building and testing](BUILDING.md) on Windows with Steam build **14787288**. Keep any existing `UIScale\original` backups intact.

1. Edit the sources in [src/](src/). For installer changes, start with [setup.template.ps1](src/setup.template.ps1) or [steam_paths.ps1](src/steam_paths.ps1).
2. [Rebuild the affected files](BUILDING.md#rebuild) before testing. Several tests read `patch.json` directly. After changing the patch, regenerate the manifest, then rebuild both PowerShell scripts. For installer-only changes, rebuild just the scripts.
3. Run the [relevant checks](BUILDING.md#run-the-checks). For a UI change, try both patch modes and check that mouse clicks still line up with the controls at each scale you test.

## Open a pull request

Explain what changed, link any related issue and list the checks you ran. Mention any modes or resolutions you couldn't test. For visible changes, include before-and-after screenshots if possible.

Review the diff and include any regenerated files that changed. Preserve the scripts' CRLF line endings so the embedded uninstaller matches the standalone copy. Keep game files, saves and the entire `original/` folder out of commits and issue attachments.
