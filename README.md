# Ani Widget — ani-cli GUI and Windows Desktop Widget

**Ani Widget is an open-source Windows GUI companion for [ani-cli](https://github.com/pystardust/ani-cli) and mpv.** Search anime, choose an episode in the terminal, and control playback from a small desktop widget. It adds a keyboard shortcut, current episode display, Next Episode, speed and audio-sync controls, streaming cache settings, and selectable ani-cli-rs backup catalogs.

**Windows 10/11 · Python 3.12+ · GPL-3.0**

## Do I need to install ani-cli separately?

**No. Ani Widget includes its own modified ani-cli script and installs that copy for you.** You do not need an existing ani-cli installation, a separate Scoop install of ani-cli, or an `ani-cli` command on PATH.

| Component | Included or installed by this project? |
| --- | --- |
| **ani-cli 5.2.1** | Its modified source script is included in this repository. `Install.cmd` copies it into `%LOCALAPPDATA%\AniWidget`; the widget runs that copy directly. |
| **ani-cli-rs 0.12.0** | Setup downloads and checksum-verifies the Windows backend for the Anikoto/Anikoto2 source choices. |
| **Widget and player adapter** | Included as source; setup installs the Python files and compiles the small Windows adapter. |
| **Python, Git for Windows, mpv, fzf** | External prerequisites. Install them yourself or run `Install.cmd -InstallDependencies` to request their installation through winget. |
| **FFmpeg** | An optional, separate prerequisite for download-first mode; not installed by the default setup. |

An existing ani-cli installation is not modified. This is a Windows widget around ani-cli's workflow, **not a replacement for mpv and not a completely terminal-free anime browser**: anime/episode selection still happens in a terminal. The playback buttons live in the widget. Ani Widget is an independent project, not the official ani-cli GUI.

## What is this ani-cli widget for?

Use it when you want the ani-cli search-and-watch workflow with desktop playback controls you can bring up using **Ctrl+Alt+A**. It is useful for changing playback speed, fixing a constant audio offset, skipping forward, going to the next episode, and seeing which episode is playing without returning to the terminal for every action. The source selector provides explicit alternatives when a catalog or media host is unavailable; it cannot guarantee that third-party streams stay online.

## Quick start

1. Download this repository with **Code → Download ZIP**, then extract it. Or clone it with Git.
2. Install the prerequisites below, then double-click **`Install.cmd`**.
3. Open **Ani Widget** from the desktop or Start menu, press **Ctrl+Alt+A**, or double-click **`Launch.cmd`**.
4. Select a source, enter an anime title, and click **Search / Play**. Select the show and episode in the terminal.

The app installs to `%LOCALAPPDATA%\AniWidget`. Setup downloads a checksum-verified ani-cli-rs release and builds the small player adapter locally; generated executables are not committed to this repository. Setup does not start playback or add a Windows startup task.

### Prerequisites

| Program | Purpose |
| --- | --- |
| [Python 3.12+](https://www.python.org/downloads/windows/) with tkinter | Runs the widget; enable Python's PATH/launcher options during setup |
| [Git for Windows](https://git-scm.com/download/win) | Provides the Bash shell and shell utilities used by ani-cli |
| [mpv](https://mpv.io/installation/) | Plays video and exposes the control connection |
| [fzf](https://github.com/junegunn/fzf) | Interactive selections in the Miruro backend |
| [FFmpeg](https://ffmpeg.org/download.html) — optional | Needed only for the optional download-first mode; put `ffmpeg` and `ffprobe` on PATH |

To install the primary prerequisites with Windows Package Manager, open a terminal in this folder and run:

```powershell
.\Install.cmd -InstallDependencies
```

Some dependency installers can ask for administrator permission. To check prerequisites without installing or changing the app:

```powershell
.\Install.cmd -CheckOnly
```

Setup also requires internet access to GitHub and the Windows .NET Framework C# compiler normally present on Windows 10/11. It overwrites the widget's installed code when rerun but preserves runtime history and downloaded files. Close the widget before updating; an already running copy keeps the old code until restarted. Pass `-NoShortcuts` to install without creating desktop/Start-menu entries.

## Features

- Streaming by default, with a target of up to **30 seconds / 128 MiB** of forward cache and HTTP 429 retry backoff.
- **Miruro**, **Anikoto**, and **Anikoto2** source choices; remembers the selected source.
- Current anime/episode display, **Next Episode**, **Continue**, and **Reload Stream**.
- **History** window with per-episode resume position, viewed time/percentage, source, and last-watched date; resume a selected episode from its saved position.
- Optional **Auto-play next episode with 1 minute left** checkbox (off by default, remembered between launches). While the widget is open and playback is active, it advances with 60 seconds of episode time remaining. Automatic and manual navigation share a guard against duplicate launches; failed automatic attempts are not retried every second. You can retry with Next Episode.
- Pause, seek, volume, mute, subtitles, fullscreen, stop, and **0.25×–4×** playback speed.
- Speed and volume carry over between episodes, stream reloads, providers, and app restarts, including changes made with mpv's keyboard controls. Settings stay in `playback-settings.json` in the installed app directory. Fix Sync and Reset 1× still explicitly reset speed.
- **Audio Earlier / Later** in 0.1-second steps, plus **Fix Sync**.
- A manual **Skip Intro (+1:30)** button and optional automatic intro skipping of up to **1:25**, leaving at least the last five seconds of the detected subtitle gap for the title card.
- Optional **download the complete episode first** for Miruro, with 24-hour expiry.
- Always-on-top toggle, desktop/Start-menu shortcuts, and **Ctrl+Alt+A** launch.

Use one active playback session at a time. The IPC connection is shared by the widget and the player it launches. Closing the widget leaves playback running; open it again to reconnect.

## Source availability

**A working catalog is not proof that its video hosts work.** Providers can reject requests, remove episodes, expire links, or rate-limit segments. More cache does not fix an unavailable host.

At the original integration test, both Anikoto catalogs listed Attack on Titan but returned **No playable sources** for episode 6. A separate Animex/Zuna investigation successfully decoded short samples at the start and at 10:00 with audio and fetched subtitles, but **Animex/Zuna is not integrated here**. No uninterrupted full-episode stability claim is made.

See [Providers and research](docs/PROVIDERS.md) for the backend details and test evidence, [Features](docs/FEATURES.md) for control behavior, and [Troubleshooting](docs/TROUBLESHOOTING.md) for errors and limitations.

## Development

The Python widget and adapters use the standard library. Windows playback and live provider tests require the external programs above.

```powershell
python -m unittest discover -s tests -v
python -m py_compile widget.py cache_episode.py rs_bridge.py rs_player.py
```

Do not run `ani-cli -U` against the bundled script: it contains local widget hooks that an upstream update can remove. Review and merge upstream changes manually. Ordinary tests do not contact streaming providers.

## Files

| File | What it does |
| --- | --- |
| `widget.py` | Tkinter interface, mpv IPC controls, source selection, cache display |
| `ani-cli` | Modified upstream ani-cli 5.2.1; Miruro search, playback, and widget navigation hooks |
| `rs_bridge.py` | ani-cli-rs JSON catalog interface, show selection, episode navigation/history |
| `rs_player.py` | mpv launch adapter that preserves the backend relay and widget controls |
| `PlayerAdapter.cs` | Small Windows executable bridge; built during setup |
| `cache_episode.py` | Optional complete-download mode and 24-hour cache cleanup |
| `watch-history.lua` / `watch_history.py` | Player-side progress recording and the history reader; progress survives closing the widget |
| `scripts/Install.ps1` | Dependency check, verified backend setup, adapter build, shortcuts |
| `scripts/Start.ps1` | Starts the installed widget without a console window |

## Privacy and local data

Widget history, selected provider, logs, resolved links, subtitles and downloads stay in the installed app's local directory. Miruro's upstream watch history normally lives in `~/.local/state/ani-cli`, or the location set by `ANI_CLI_HIST_DIR`; source requests still go to the selected third-party services. This repository contains no personal runtime data or downloaded episodes. Logs may contain temporary stream URLs: do not upload logs publicly without redacting them.

To uninstall, close the widget and player, remove `%LOCALAPPDATA%\AniWidget`, and remove the Ani Widget shortcuts. Shared prerequisites are managed separately through Windows Installed Apps.

## License and credits

Released under [GNU GPL version 3](LICENSE). This project includes a modified copy of [pystardust/ani-cli](https://github.com/pystardust/ani-cli) and integrates [vorlie/ani-cli-rs](https://github.com/vorlie/ani-cli-rs). See [Third-party notices](THIRD_PARTY.md). It is an independent project and is not endorsed by those maintainers. No anime media is distributed with the project; use third-party sources only where you are authorized to access their content.
