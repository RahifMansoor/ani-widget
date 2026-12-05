# Contributing

Keep changes focused and document limitations. Run the offline tests before proposing a patch:

```powershell
python -m unittest discover -s tests -v
python -m py_compile widget.py cache_episode.py rs_bridge.py rs_player.py
```

For playback changes, test the adapter with local media first. Live provider checks should be small, spaced out and opt-in. Respect rate limits and authentication boundaries. Never commit provider session dumps, cookies, complete signed media URLs, downloaded episodes, watch history or personal configuration.

For a new provider, verify search, the intended season/episode, actual audio/video decoding, headers, title display, Next/Reload behavior and failure handling. Distinguish a short media sample from an uninterrupted episode test. Do not add a selectable source based solely on a working search endpoint.

Preserve upstream notices and use a GPL-compatible license for contributions. Explain any new dependency, the tested platforms and unresolved source limitations in the pull request.
