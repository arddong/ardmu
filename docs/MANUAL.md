# ArdMusic User Manual

ArdMusic is a free, simple music player for Windows. Add your songs and listen. Its one special trick: **every song plays at the same volume**, so a quiet old recording and a loud new one sound equally loud, and you never have to reach for the volume knob between tracks.

Version 0.1.9 · Windows 10/11 (64-bit) · 7 languages · GPLv3 open source

---

## 1. Install

1. Download `ArdMusic_Setup_0.1.9.exe` from the [Releases](../../releases) page.
2. Run it. No administrator rights are needed; it installs for your user only.
3. The installer and the app both follow your Windows language.

Optional: tick **"Open audio files with ArdMusic"** during setup so double-clicking an MP3/WAV opens it here.

## 2. The screen

![ArdMusic main window](screenshots/ardmu_en.png)

- **Top:** the song now playing, its time, and a level meter
- **Buttons:** previous · stop · play · next · **Fade** (gently fades the song out)
- **Next ›** shows which song comes next
- **Playlist:** list selector, **Open**, **Clear**, **Collapse**
- **Bottom:** Repeat · Shuffle · **Level match** · Volume, key hints and the **language box**

Press **Collapse** to hide the playlist and keep a small player on screen.

## 3. Listen to music

1. **Add songs.** Drag files or whole folders onto the window, or press `Ctrl+O`.
2. **Press `Space`** (or double-click a song) to play.
3. **Leave Level match on.** ArdMusic measures each song once and evens out the volume. Turn it off if you want every file exactly as it was mastered.
4. **Repeat / Shuffle** at the bottom work as you'd expect.
5. **Several lists:** keep separate playlists (for example "Morning", "Work", "Drive") and pick one from the list selector.

## 4. Keys

| Key | What it does |
|---|---|
| `Space` | Play / pause |
| `Enter` | Play the selected song |
| `←` / `→` | Skip back / forward 5 seconds |
| `↑` / `↓` | Volume up / down |
| `1`–`9` | Play that song in the list |
| `F` or `N` | Fade the song out gently and stop before the next one |
| `I` / `O` | Start / end the song at this point (skip a long intro or outro) |
| `Ctrl+O` | Add files |
| `Delete` | Remove the selected song from the list |

**Timer:** right-click a song to make it start, or fade out, at a set time — handy as a gentle alarm or a sleep timer.

## 5. Change the language

Click the language box at the **bottom right** and pick one:

한국어 · English · 日本語 · 简体中文 · Español · Português · العربية

The screen switches immediately and **the music keeps playing**. Your choice is remembered next time. (If the playlist is collapsed, press **Expand** first; the box is hidden while collapsed.)

## 6. Build from source

Windows 10/11 x64, Python 3.13.

```
pip install PyQt5 numpy soundfile sounddevice imageio-ffmpeg pyinstaller
build.bat
```

Run `python test/test_i18n.py` to check all languages.

## 7. Add your language

All screen text is in `src/lang/<code>.json`. Copy `en.json`, set `_code` and `_name`, translate the values, keep every `{}`. Pull requests welcome.

## 8. License

ArdMusic is free software under the **GNU GPL v3**. It uses PyQt5 (GPL v3) and ships an FFmpeg build (GPL). See `LICENSE` and `THIRD_PARTY_LICENSES.md`.
