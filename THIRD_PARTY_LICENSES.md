# Third-party components in the ArdMusic installer

Checked 2026-12-09 against the build environment of version 0.1.9.

| Component | Version | License | Shipped in installer | Effect on publishing |
|---|---|---|---|---|
| PyQt5 | 5.15.11 | GPL v3 (or Riverbank commercial) | yes | Public binary ⇒ whole program under GPL v3, source must be offered |
| Qt 5 (PyQt5-Qt5) | 5.15.2 | LGPL v3 | yes (DLLs) | Keep DLLs replaceable (folder build does) |
| ffmpeg (via imageio-ffmpeg, gyan.dev 7.1 essentials) | 7.1 | GPL v3 build | yes (`ffmpeg-win-x86_64-v7.1.exe`) | Separate executable; GPL notice and source offer required |
| imageio-ffmpeg | 0.6.0 | BSD-2-Clause | yes | notice |
| numpy | 2.4.6 | BSD-3-Clause and others | yes | notice |
| soundfile | 0.13.1 | BSD-3-Clause | yes | notice |
| libsndfile (bundled with soundfile) | – | LGPL 2.1 | yes (DLL) | Keep DLL replaceable |
| sounddevice | 0.5.5 | MIT | yes | notice |
| PortAudio (bundled with sounddevice) | – | MIT | yes (DLL) | notice |
| PyInstaller bootloader | 6.22.3 | GPL v2+ with bootloader exception | yes | no restriction |
| Inno Setup | 7 | Inno Setup License | installer only | no restriction |

## Options before a public release (decision for the owner)

1. Release ArdMusic under GPL v3 with full source.
2. Buy a PyQt5 commercial license and replace the GPL ffmpeg with an LGPL build. Then the source can stay closed.
3. Port the UI to PySide (LGPL) and use an LGPL ffmpeg build. Then the source can stay closed.

Until that decision is made, the installer is distributed privately only.
