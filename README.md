# ArdMusic

A small Windows audio player for live events. Every track you drop in is played at the same loudness, so the operator does not have to ride the fader between songs that were mastered at different levels.

![ArdMusic in English](docs/screenshots/ardmu_en.png)

**Download:** [latest installer](../../releases/latest) · **Manual:** [docs/MANUAL.md](docs/MANUAL.md)

## What it does

- **Level match** – measures each file (LUFS) and raises or lowers it to one target level. Turn it off to play files untouched.
- **Fade & cue (F or N)** – fades the current track out over a few seconds and parks the next one; press Space to start it.
- **In / Out points (I / O)** – start or end a track anywhere.
- **Schedule** – start a track, or fade-stop, at a set time (e.g. 14:30).
- **Several lists** – keep one playlist per event or segment. Lists don't switch while something is playing.
- **Meters** – L/R level meter, spectrum and short-term loudness of what is actually going out.
- **Repeat / Shuffle**, drag-and-drop files or folders, double-click audio files to open them in ArdMusic.

## Languages

한국어 · English · 日本語 · 简体中文 · Español · Português · العربية

On first launch ArdMusic follows the Windows display language (Korean if that language isn't available). Change it any time from the box at the bottom right; it switches immediately, without stopping playback, and is remembered.

| | | |
|---|---|---|
| ![ko](docs/screenshots/ardmu_ko.png) | ![ja](docs/screenshots/ardmu_ja.png) | ![zh-CN](docs/screenshots/ardmu_zh-CN.png) |
| ![es](docs/screenshots/ardmu_es.png) | ![pt](docs/screenshots/ardmu_pt.png) | ![ar](docs/screenshots/ardmu_ar.png) |

### Adding a language

All screen text lives in `src/lang/<code>.json`. The keys are the Korean source strings; copy `en.json`, set `_code` and `_name`, translate the values and keep every `{}` placeholder. `python test/test_i18n.py` checks that no string is missing and that no Korean is left on screen.

Shared stage vocabulary (Play, Stop, Fade, Cue, …) follows one glossary so that ArdMusic and the other arddong show tools use the same words.

## Keys

| Key | Action |
|---|---|
| Space | Play / pause |
| F / N | Fade out → cue next |
| 1–9 | Jump to track |
| I / O | Set in / out point |
| Ctrl+O | Add files |

## Install

Run `ArdMusic_Setup_<version>.exe`. It installs for the current user only (no administrator rights) and the installer itself follows the Windows language.

## Build from source

Windows 10/11 x64, Python 3.13.

```
pip install PyQt5 numpy soundfile sounddevice imageio-ffmpeg pyinstaller
build.bat        # PyInstaller folder build, then Inno Setup 7 installer
```

`build.bat` uses `python` on PATH and Inno Setup 7 in its default place; set `PY` / `ISCC` first to override.

Tests: `python test/test_i18n.py` (languages, screenshots, remembered setting).

## License

ArdMusic is free software released under the [GNU General Public License v3](LICENSE). It links PyQt5 (GPL v3) and ships a GPL ffmpeg build; see [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).
