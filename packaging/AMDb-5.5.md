## What’s new

- **Display and navigation.** Choose System, Light or Dark, adjust interface and poster-title text sizes independently, and pick a high-contrast accent for the active alphabet tab. Set the startup view and poster size. Resize or hide the filter sidebar, and optionally restore filters when reopening AMDb.
- **Movie imports.** AMDb tries the adjacent years when an exact title and year lookup comes up empty. A unique match can be added automatically. Ambiguous titles can still be resolved by selecting a result or entering an IMDb ID.
- **Posters.** Missing posters can be reviewed during or after an import. Search online, then drop in an image file or a direct image link. The list-view details magnifier and critic rating badges remain visible when desktop icons are unavailable.
- **Playback and settings.** Choose a preferred player or use the system default, including for multipart films. Test OMDb credentials from Preferences, and remember separate movie and backup folder locations. Linux file pickers prefer the desktop chooser when available.
- **Backups and stability.** Existing 5.1-format backups can be restored. New backups omit API credentials, and restoring a catalogue preserves local preferences. Optional recovery backups run before replacing or resetting a catalogue. Reset can also clear downloaded posters. This release fixes crashes involving logs, catalogue deletion, IMDb ID selection and personal ratings.

## Downloads

| Platform | Archive | Launch |
| --- | --- | --- |
| Linux x64 | `AMDb-5.5-Linux-x64.tar.gz` | Run `./AMDb/AMDb` |
| Windows x64 | `AMDb-5.5-Windows-x64.zip` | Open `AMDb.exe` inside the extracted `AMDb` folder |
| macOS Apple Silicon | `AMDb-5.5-macOS-arm64.zip` | Open `AMDb.app` |
| macOS Intel | `AMDb-5.5-macOS-x64.zip` | Open `AMDb.app` |

Python is bundled. The Windows build is unsigned and the macOS builds are not Apple-notarized, so the OS may show a security prompt.

All four packages passed first-launch checks on native GitHub Actions runners. The Linux package was also tested on Linux Mint. [Build results](https://github.com/hamwisk/AMDb/actions/runs/48144209667)
