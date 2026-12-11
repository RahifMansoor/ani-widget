# Controls and behavior

## Launch and choose an episode

The desktop shortcut, Start menu shortcut, `Launch.cmd`, and Ctrl+Alt+A open or focus the widget. Windows manages the shortcut hotkey, so another app's hotkey assignment may conflict.

Choose a source before searching. Leave the title empty to be prompted in the terminal. Episode is optional; a number such as `6` or range such as `6-8` is accepted. Choose quality and Sub/Dub, click Search / Play, and finish selection in the terminal. Source quality labels are best-effort: a provider may ignore an unavailable requested resolution.

Continue uses the selected backend's history. The two backup catalogs have separate entries in `rs-history.json`; Miruro uses ani-cli's history location.

Next Episode uses the provider's actual episode list rather than assuming the next integer exists. Reload Stream fetches links again and resumes approximately two seconds before the captured position at 1×. It disables automatic intro skipping when reloading through Miruro. Choosing a different backup provider before Reload/Next requires an exact title match; use Search / Play if the catalog spells the title differently. Catalogs are not silently switched.

## Episode watch history

Click **History** to see episodes ordered by last watched. Each row shows the anime, episode, source/audio mode, saved resume position and total duration, and the unique media time viewed with its percentage. Double-click a row or use **Resume Selected** to resolve that same episode/provider and resume about two seconds before the saved position. Streaming remains the default. Resume still depends on the source being available.

After playback closes or finishes, the widget displays **Last played: title Episode number**. Manual **Next Episode** uses that saved episode when no player is running, including after reopening the widget. It follows the currently selected source; changing catalogs may require matching the title there. Auto-next never uses an offline cached sample to trigger playback.

Progress is recorded in mpv every second and saved locally about every five seconds and on pause/close, including while the widget is closed. Replayed sections count once; large seek jumps and intro skips do not count as viewed. Percentages are estimates of media coverage, not wall-clock time (two media minutes at 2× count as two viewed minutes). Entries remain separate for each provider and Sub/Dub because editions may have different timings. History is not deleted by the 24-hour download cleanup.

The file is `%LOCALAPPDATA%\AniWidget\watch-history.json`, with a recovery backup. It contains titles, source IDs, progress and viewing intervals, never signed media URLs. New tracking cannot reconstruct the timestamp or viewing coverage of sessions watched before this feature existed. When the widget can connect to an already running player, it attaches tracking for the rest of that session.

## Playback controls

All controls operate through mpv's local Windows named pipe. Start playback through the widget for those controls to connect.

- **Seek:** back/forward 10 seconds.
- **Speed:** changes by 0.25×, limited to 0.25×–4×; Reset returns to 1×.
- **Audio Earlier / Later:** adjusts audio delay by −0.1/+0.1 second. Use Earlier when sound trails the picture; Later when sound precedes it. Reset Audio restores zero delay.
- **Fix Sync:** resets speed and audio/subtitle delays, enables automatic hardware decoding/cache pause, seeks at the current position, and turns off automatic intro skipping. It cannot repair a mismatched source track.
- **Stop:** closes the current player; terminal processes may remain visible until their session is dismissed.

## Intro skipping

The manual button appears when an anime episode is detected and seeks forward exactly 90 seconds from the current position.

Automatic skipping is a heuristic based on a separate VTT/SRT subtitle timeline. It looks for **85–100-second gaps beginning within the first 15 minutes** and seeks up to **1:25 from the gap's start**, leaving at least the last five seconds for title cards. It skips each gap once and does not seek backward if playback is already in that final section. A silence/action scene can be mistaken for an intro. Burned-in subtitles, unavailable tracks, and unsupported subtitle formats cannot be analyzed. Turn off the checkbox if it skips incorrectly. ASS subtitle timelines are not parsed by this detector.

## Cache and downloads

Streaming requests up to 30 seconds / 128 MiB forward buffering and a 5-second startup/resume buffer. A smaller prefetch target reduces bursts of segment requests. The FFmpeg HTTP path retries HTTP 429 responses with `Retry-After` support, with bounded retry counts and a 180-second total-delay budget. HLS uses sequential HTTP requests with limited segment retries. This was verified against a local HLS server that rejects one segment three times before allowing it; live-source reliability is not guaranteed. These settings were tested with mpv 0.42; older builds without `curl-enabled` need an mpv update.

These are limits/targets; actual cached duration depends on bitrate, network speed, the media format, and upstream service availability. A persistent block can still exhaust retries. The displayed video cache does not measure a separate external audio stream's cache.

Download-first is **off by default** and currently available only on Miruro. It saves the selected episode locally before replacing playback, remuxes tracks with FFmpeg, and reuses completed downloads for the same show/episode/audio/quality. Required audio/video failures abort; a failed optional subtitle file is explicitly reported and can result in a download without subtitles. HTTP 403 and 429 errors are distinguished. This mode is not guaranteed to complete against sources that reject downloads or throttle media segments.

Completed downloads expire 24 hours after completion, not 24 hours after last viewing. Cleanup runs when the widget opens, hourly while open, and before downloading. Active local playback is excluded. If the app is closed, removal is deferred until the next run. Partial downloads expire after 24 hours without updates. Open Downloads opens the cache directory for manual management.
