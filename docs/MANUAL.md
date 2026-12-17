# ArdMusic Operator Manual

ArdMusic is a free Windows audio player for live events: ceremonies, conferences, award shows, school events. It does one job well: **every track comes out at the same loudness**, so the operator never has to chase the fader between a quiet ballad and a loud pop song.

Version 0.1.9 · Windows 10/11 (64-bit) · 7 languages · GPLv3 open source

---

## 1. Install

1. Download `ArdMusic_Setup_0.1.9.exe` from the [Releases](../../releases) page.
2. Run it. No administrator rights are needed; it installs for the current user only.
3. The installer and the app both follow your Windows language.

Optional: tick **"Open audio files with ArdMusic"** during setup so double-clicking an MP3/WAV opens it here.

## 2. The screen

![ArdMusic main window](screenshots/ardmu_en.png)

- **Top:** now playing, time and the live level meter (what is actually going out)
- **Transport:** previous · stop · play · next · **Fade**
- **Next ›** shows the cued track
- **Playlist:** list selector, **Open**, **Clear**, **Collapse**
- **Bottom:** Repeat · Shuffle · **Level match** · Volume, key hints and the **language box**

Press **Collapse** to hide the playlist and keep only the transport bar on screen.

## 3. Before the show (5 minutes)

1. **Load tracks.** Drag files or whole folders onto the window, or press `Ctrl+O`.
2. **Leave Level match on.** ArdMusic measures each file (LUFS) and plays them all at one level. Turn it off only if a file must play exactly as mastered.
3. **Set in/out points** if a track has a long silent intro or you only need the chorus: play it, press `I` where it should start and `O` where it should end.
4. **Make one list per segment** (opening, awards, break). Lists cannot be switched while something is playing, so you cannot change the list by accident mid-show.
5. **Check the meter** with the real PA before doors open.

## 4. During the show

| Moment | Press | What happens |
|---|---|---|
| Start music | `Space` | Plays the selected track |
| MC starts talking | `F` or `N` | Fades out over a few seconds (no hard cut) and parks the next track |
| Next moment is ready | `Space` | Starts the parked track |
| Jump to a track | `1`–`9` | Starts that track directly |
| Pause | `Space` | Pauses / resumes |

**Schedule:** right-click a track to make it start, or fade-stop, at a set clock time (for example 14:30), useful for walk-in music that must end exactly when the program starts.

**Repeat / Shuffle:** for background music during breaks.

## 5. Change the language

Click the language box at the **bottom right** and pick one:

한국어 · English · 日本語 · 简体中文 · Español · Português · العربية

The screen switches immediately and **playback is not interrupted**. Your choice is remembered next time. (If the playlist is folded, press **Expand** first; the box is hidden while collapsed.)

## 6. Tips from real events

- Keep the house PA fader at one position and let ArdMusic do the leveling.
- Never stop music with `Space` while the MC is about to speak; press `F` and the next track waits for you.
- `←` / `→` skip 5 seconds, `↑` / `↓` change volume, `Enter` plays the selected track.
- For a 10-minute guest introduction, put one long track and set Repeat; fade it with `F` when the last guest sits down.

## 7. Build from source

Windows 10/11 x64, Python 3.13.

```
pip install PyQt5 numpy soundfile sounddevice imageio-ffmpeg pyinstaller
build.bat
```

Run `python test/test_i18n.py` to check all languages.

## 8. Add your language

All screen text is in `src/lang/<code>.json`. Copy `en.json`, set `_code` and `_name`, translate the values, keep every `{}`. Pull requests welcome.

## 9. License

ArdMusic is free software under the **GNU GPL v3**. It uses PyQt5 (GPL v3) and ships an FFmpeg build (GPL). See `LICENSE` and `THIRD_PARTY_LICENSES.md`.

Made by arddong for real event operators.
