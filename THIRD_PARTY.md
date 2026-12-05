# Third-party notices

## ani-cli

- Project: https://github.com/pystardust/ani-cli
- Bundled base version: **5.2.1**
- License: **GNU GPL v3**; original license notices remain in `ani-cli`.
- Local modifications: widget state export, Next/Reload entry points and provider-ID resolution, ready marker, background subtitle timeline retrieval, and the optional download-first handoff.
- The upstream project and its contributors retain their copyrights. This repository is an independent derivative/integration, not an upstream release.

## ani-cli-rs

- Project: https://github.com/vorlie/ani-cli-rs
- Setup pins release **0.12.0**, Windows x86-64 portable ZIP.
- License: **GNU GPL-3.0-only**. Setup copies the upstream license beside the downloaded binary.
- Archive SHA-256: `cb6b5b8a43a963dcfd00ac8e9c407281240581dc18f2826883e703bf045c3b6e`.
- The executable is downloaded during setup and is not committed here. Source for the pinned release is available from the upstream release/tag.

## External prerequisites

Python, Tcl/Tk, Git, mpv, fzf and optional FFmpeg are separately installed programs. Their licenses and distribution terms remain with their respective projects. This repository does not redistribute their binaries.

## Provider research

Curd's provider implementations were read to identify publicly available provider workflows and to guide isolated availability probes. The Animex/Zuna, Ani.pm, AniPub, Senshi and AniWaves research is documented in `docs/PROVIDERS.md`; those implementations are not included or integrated here.
