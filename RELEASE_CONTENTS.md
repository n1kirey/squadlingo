# Release contents

What goes into the GitHub repository and what players get in the zip files.

## Repository (this folder)

```
README.md, README.ru.md      description for people (English is the main one, Russian is README.ru.md)
CHANGELOG.md                 version history
LICENSE                      MIT
THIRD_PARTY_LICENSES.md      licenses of everything included in the builds (made by licenses.py)
RELEASE_CONTENTS.md          this file
.gitignore                   builds, zips, __pycache__, logs and personal files never get into git
.gitattributes               .bat files are stored with Windows line endings (CRLF)
requirements.txt             Python packages
*.py                         program code
  main.py                    start-up, main window and menus
  paths.py                   APP_NAME, APP_SUBTITLE, REPO, VERSION: the name and address change only here
  bugreport.py, updates.py   "Report a problem", update check
  compare_ocr.py, compare_translators.py   developer tools (not included in the builds)
  release.py, licenses.py    release: builds, zips, SHA256SUMS.txt, license list
lang/                        interface languages ui_*.json
profiles/                    default game profiles (War Thunder, Helldivers 2), phrases, slang
docs/screenshots/            window screenshots for the README
app.ico, app.png, make_icon.py   icon
windows_ocr.ps1              Windows OCR for the OCR comparison (developer only)
app.spec                     PyInstaller build (full and lite), exe properties
build.bat                    build the full program
pack.bat                     release: both builds, zips, SHA256SUMS.txt
check.bat                    all tests, no game needed
screenshots.bat              screenshots of all windows in all languages (game must be closed)
tests/                       tests (run_all.py, test_*.py, helpers.py)
  data/screens/              synthetic reference chat frames (made-up nicks) + expected.json
  data/make_screens.py       how those frames are drawn
  data/war_thunder_slang_extra.json   slang file for the import test
  screens_ui.py              window screenshots (tests/screens_ui is not in git)
```

**Not** in the repository: builds (`Squadlingo/`, `Squadlingo-lite/`), zips, `__pycache__`, logs, the player's
keys and settings, game screenshots, working notes and old versions. File names in the repository are
English only.

## Zip files for players (GitHub Releases)

Made by `pack.bat` (release.py) in the `release` folder next to the source folder:

```
Squadlingo-<version>-full.zip
  Squadlingo/
    Squadlingo.exe
    _internal/               Python, libraries, default profiles, languages, recognition models
    README.md, README.ru.md, CHANGELOG.md, LICENSE, THIRD_PARTY_LICENSES.md
Squadlingo-<version>-lite.zip
  Squadlingo-lite/
    Squadlingo.exe
    _internal/               the same without screen recognition (RapidOCR, onnxruntime, opencv, numpy)
    README.md, README.ru.md, CHANGELOG.md, LICENSE, THIRD_PARTY_LICENSES.md
SHA256SUMS.txt               "checksum *zip_name" for both archives
```

The zips contain **nothing** for developers: no source code, no `tests`, no `check.bat` or other .bat files,
no translator/OCR comparison tools, no working notes, old versions, settings or keys. `release.py` checks this
before packing and stops if anything extra got in (a test checks the same). The built program has no "Tools"
menu at all, even with `"developer": true`.

## Renaming the program

1. `paths.py`: `APP_NAME` (and `REPO` if the GitHub address changes). Add the old name to `OLD_DATA_NAMES`:
   then the settings folder `%APPDATA%\<old name>` is copied to the new one on the first start.
   Do not touch `FIRST_NAME`: the key "salt" and the old profile file format come from it.
2. Window titles, exe and build folder names, zip names, the settings folder and texts with `{app}` change
   by themselves.
3. By hand: titles and paths in `README.md`, `README.ru.md`, this file, the icon. The test "README uses the
   same name as APP_NAME" reminds you if something is forgotten.
4. **Never change** `keystore.ENTROPY` and `paths.FIRST_NAME`: otherwise saved translator keys cannot be decrypted.
