# AMDb 5.5 stability test build

Edit → Preferences → Display Options controls theme, interface text size, poster title size and the selected alphabet tab colour. OK applies and saves changes. Existing 5.1-format catalogues and backups remain compatible.

This ZIP contains a Linux source build based on AMDb commit `d10900f`. It includes the PyQt5 UI and starts with an empty catalogue. The launcher creates a profile named `.amdb-test` inside the extracted folder and reuses it on subsequent launches. Your usual AMDb settings and catalogue are outside this profile.

Drag the divider beside the filters to resize the sidebar. Use **Show Filters** above the catalogue or in **View** (Ctrl+Shift+F) to toggle it. AMDb remembers the sidebar layout when you close the app.

In **General Application Preferences**, choose a player executable to use for Play in either catalogue view or the movie details. Use default restores the desktop player.

Database backups contain the catalogue, posters and database format marker. Restoring a backup keeps the current local preferences and API credentials. Optional recovery backups are saved in the profile's recovery folder before importing a backup or resetting the catalogue.

## Start on Linux Mint or Ubuntu

Open a terminal in the extracted folder and run:

```sh
sudo apt install python3-pyqt5 python3-pil python3-requests python3-send2trash
sh launch-amdb.sh
```

If you prefer a virtual environment:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
AMDB_PYTHON="$PWD/.venv/bin/python" sh launch-amdb.sh
```

## Test the original symptoms

1. Open **View → View Log** immediately after launch. The log lives at `.amdb-test/logs/main_log.log`.
2. Open **Edit → Preferences** and enter your OMDb API key. Under **File → Add Movies**, select a small folder with a couple of films. Filenames in the form `Title (Year).mkv` are easiest to match.
3. Try another scan in search mode and cancel one of the match dialogs. If more results are queued, the next match should open and the import should finish.
4. For a file whose name includes the wrong year, enter its IMDb ID in the match picker and press **Enter** or click **Look up**. Check the returned title and year, then click **OK** to save the match.
5. Close and reopen AMDb. The catalogue should still show the entries that succeeded. Add another movie.
6. Turn off **View → Grid View**. Use **Delete Movie** beside a test entry and leave both file-deletion options unchecked. Confirm that the entry disappears from AMDb and that its video stays on disk.

Use a separate test folder with copies of media if you also want to try moving files to the trash.

## Missing or incorrect posters

After an import, AMDb offers to fill in missing posters. Search online, then drop in an image file or a direct image link. You can also choose a file or paste a link into the dialog. Preview the image and click **Save poster**, or skip the current poster or all remaining posters. The movies are already in the catalogue.

For movies already in the catalogue, open **Movie Details** and use **Add poster** or **Change poster**. If an image link opens a web page, use your browser's **Copy image address** option or save the image to a file.

## Filename year differs from OMDb

In automatic matching mode, if the original title and year return no match, AMDb also checks one year later and one year earlier. A single nearby movie with the same title is added using its OMDb year. If both nearby years match different movies, the picker shows both choices. Search mode still asks you to choose a match.

## Watched status and personal ratings

Open a movie, check **Watched**, then click **Rate Movie**. Set a score from 0 to 100 and save it. Reopen the movie to confirm that the score and watched status persisted. The critic badges remain clickable even when a clean profile has no logo files.

## Folder selection and catalogue reset

Add Movies, backup import and export, poster selection, and movie path repair use the desktop GTK picker on Linux when Zenity is available. If you see the Qt picker and want the desktop picker on Linux Mint or Ubuntu, install Zenity with `sudo apt install zenity` and relaunch.

Use **Edit → Reset Data** to clear the catalogue. Select **Also clear downloaded posters** in the confirmation to empty the AMDb poster cache as well. The checkbox starts unchecked. The movie files and exported backups are outside the poster cache.
