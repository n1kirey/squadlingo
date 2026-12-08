*[Русская версия](README.ru.md)*

# Squadlingo — Game Chat Translator

*Game chat translator for War Thunder and Helldivers 2.*

Squadlingo reads the chat of an online game, translates other players' messages into your language and
helps you reply in theirs. It runs in its own window next to the game (or on a second monitor,
or on your phone). Windows only.

![Main window](docs/screenshots/main_en.png)

## Supported games

| Game | How the chat is read | Build |
|---|---|---|
| War Thunder | the game's own local web page (`127.0.0.1:8111`), the same one the official map uses | full or lite |
| Helldivers 2 | screenshots + text recognition (OCR) of the chat area | full |

Other games can be added as profiles (a profile is a JSON file; export/import as `.squadlingo`).
A game is only added after checking where its chat can be read and what its rules and anti-cheat say.

## Features

- Lines like `[PL] Ivan: translation` with the original underneath; language detection per player,
  manual language choice with one click.
- **Reply (F8):** type in your language, the translation goes to the clipboard, you paste it with Ctrl+V.
  The reply goes to "All" by default, in the most common language of the battle.
- **Phrases (F9):** your own phrase catalog, keys 1–9, translated in advance.
- Free translators by default (Google, MyMemory); optional DeepL, Microsoft, Google Cloud,
  LibreTranslate or a local AI model (Ollama, LM Studio) with your own keys. Keys are encrypted with Windows DPAPI.
- Slang dictionary (common and per game), blacklist, mention highlighting, back-translation of your reply.
- Output: program window, second monitor, compact mode, a page for your phone on the home network,
  an optional click-through overlay.
- Interface in English, Russian, Spanish, Chinese and Japanese; you can add your own language file.

| | |
|---|---|
| ![Reply](docs/screenshots/reply_en.png) | ![Translator settings](docs/screenshots/translator_en.png) |
| ![Chat source](docs/screenshots/source_en.png) | ![Japanese interface](docs/screenshots/main_ja.png) |

## Safety

- **No injection, no memory reading, no game file changes.** Squadlingo only reads the chat: from the
  game's local web page (War Thunder) or from screenshots (Helldivers 2), like a screen recorder.
- **It never presses keys or clicks in the game.** Your reply goes to the clipboard; you paste it yourself.
- **The phone page** works only on your home network (plain HTTP, 6-digit code, off by default).
  Do not turn it on in public Wi-Fi. See "Phone and Windows Firewall" below.
- **The overlay** is off by default and asks for confirmation.

> ⚠️ **Anti-cheat warning.** Helldivers 2 uses Easy Anti-Cheat. We could not find any official
> permission or ban for programs that read the screen, and there is no guarantee the anti-cheat will
> not flag such a program. The Gaijin license agreement forbids third-party programs that interfere with
> the game; players argue on the forum whether windows on top of the game are allowed. Turning on screen
> reading or the overlay is your own decision. Squadlingo shows this warning before the first use.

## Download

Get the latest release from [Releases](https://github.com/n1kirey/squadlingo/releases):

- `Squadlingo-<version>-full.zip` — everything, including screen recognition (~330 MB unpacked). Needed for Helldivers 2.
- `Squadlingo-<version>-lite.zip` — without screen recognition (~50 MB). Enough for War Thunder.
- `SHA256SUMS.txt` — checksums. Check in PowerShell: `Get-FileHash .\Squadlingo-<version>-full.zip -Algorithm SHA256`
  and compare with the line in the file.

Unpack the zip anywhere and run `Squadlingo\Squadlingo.exe` (keep the `_internal` folder next to it). Python is not needed.
The program is not signed yet, so Windows SmartScreen may warn: "More info → Run anyway".
Some antivirus programs (for example Bkav) may also report a false positive for the unsigned exe. You can check
the download against `SHA256SUMS.txt`; the source code is open, and you can build the exe yourself with `build.bat`.

Your settings live in `%APPDATA%\Squadlingo` and survive updates. If you used an earlier version under
the previous working title, its settings are copied here on the first start (the old folder is kept).

**Update check:** at startup Squadlingo makes one request to GitHub to see the latest version number; nothing is
downloaded. You can turn it off: Settings → Check for updates at startup.

## Phone and Windows Firewall

The first time you turn on the phone page, Windows asks whether to allow Squadlingo on the network.
Tick **"Private networks"** and click "Allow access"; do not tick "Public networks".

If you click **"Cancel"**, Windows blocks it and the page simply won't open on your phone. To undo it:
Control Panel → Windows Defender Firewall → "Allow an app or feature through Windows Defender Firewall" →
"Change settings" → find Squadlingo and tick **"Private"** → OK.

## Known limitations

- **War Thunder message length** is about 230 characters; the game cuts longer text. Squadlingo does not split
  replies for you: keep the reply short or send it in several parts (F8 for each part).
- **SmartScreen and antivirus.** `Squadlingo.exe` is not code-signed yet, so Windows SmartScreen may show
  "Windows protected your PC" ("More info → Run anyway"), and an antivirus may be suspicious of it (this
  happens to unsigned programs built with PyInstaller). Download only from
  [Releases](https://github.com/n1kirey/squadlingo/releases) and check the checksum: in PowerShell
  `Get-FileHash .\Squadlingo-<version>-full.zip -Algorithm SHA256` must match the line in `SHA256SUMS.txt`
  of the same release. If it does not match, do not run it.
- **Phone page and firewall** — see "Phone and Windows Firewall" above.
- Windows only. Screen recognition (Helldivers 2) is in the full build only.

## Reporting a problem

Settings → Report a problem… shows the report first (version, Windows, last log lines with keys, chat text,
nicks and your user name removed). The button copies it and opens a new GitHub issue; you paste it there.
Squadlingo sends nothing by itself.

## Your own interface language

Settings → Language → Folder for your own languages… opens `%APPDATA%\Squadlingo\lang`. Copy `ui_en.json` there
as `ui_<code>.json` (for example `ui_uk.json`), set `"language.name"`, translate the texts and restart.
Do not translate placeholders in braces like `{nick}`, `{n}`, `{app}`. Corrections to the built-in translations
(made with AI) are welcome.

## Building from source

Python 3.14 on Windows:

```
python -m pip install -r requirements.txt
python main.py             # run from source
python tests\run_all.py    # tests, no game needed (or check.bat)
python release.py          # full + lite builds, zips and SHA256SUMS.txt (or pack.bat)
```

Comments in the code are in Russian. See [CHANGELOG.md](CHANGELOG.md) for the history.

## License

MIT — see [LICENSE](LICENSE). Third-party components and their licenses: [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).
War Thunder and Helldivers 2 are trademarks of their owners; this project is not affiliated with them.
