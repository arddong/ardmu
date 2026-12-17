# ArdMusic

A free, simple music player for Windows. Every song you add plays at the same volume, so you don't have to turn the volume up and down between quiet and loud tracks.

![ArdMusic in English](docs/screenshots/ardmu_en.png)

**Download:** [latest installer](../../releases/latest) · **Manual:** [docs/MANUAL.md](docs/MANUAL.md)

## What it does

- **Same volume for every song** – measures each file (LUFS) once and evens out the level. Turn *Level match* off to hear files untouched.
- **Simple playlists** – drag in files or folders; keep several lists and switch between them.
- **Gentle fade (F)** – fades the song out instead of cutting it off.
- **Skip intros (I / O)** – start or end a song anywhere.
- **Timer** – start or fade out a song at a set time (alarm / sleep timer).
- **Level meter**, Repeat, Shuffle, and double-click audio files to open them here.

## Languages

한국어 · English · 日本語 · 简体中文 · Español · Português · العربية

ArdMusic follows the Windows display language on first launch. Change it any time from the box at the bottom right; it switches immediately, the music keeps playing, and the choice is remembered.

| | | |
|---|---|---|
| ![ko](docs/screenshots/ardmu_ko.png) | ![ja](docs/screenshots/ardmu_ja.png) | ![zh-CN](docs/screenshots/ardmu_zh-CN.png) |
| ![es](docs/screenshots/ardmu_es.png) | ![pt](docs/screenshots/ardmu_pt.png) | ![ar](docs/screenshots/ardmu_ar.png) |

### Adding a language

All screen text lives in `src/lang/<code>.json`. The keys are the Korean source strings; copy `en.json`, set `_code` and `_name`, translate the values and keep every `{}` placeholder. `python test/test_i18n.py` checks that no string is missing and that no Korean is left on screen.

## Keys

| Key | Action |
|---|---|
| Space | Play / pause |
| ← / → | Skip 5 seconds |
| ↑ / ↓ | Volume |
| 1–9 | Play that song |
| F / N | Fade out |
| I / O | Set start / end point |
| Ctrl+O | Add files |

## Install

Run `ArdMusic_Setup_<version>.exe`. It installs for your user only (no administrator rights) and the installer follows the Windows language.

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
