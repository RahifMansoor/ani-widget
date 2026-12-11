# Troubleshooting

## Player closes or appears to crash

Player sessions write detailed mpv logs under `%LOCALAPPDATA%\AniWidget\logs`.
`player-events.jsonl` records file loads, exit reasons and the latest playback
position. An `end-file` reason of `eof` means the input ended, `quit` means a
close was requested, and `error` means playback failed. A native process crash
may leave no final event; correlate its timestamp with Windows Event Viewer
Application Error / Windows Error Reporting entries. These records distinguish
normal navigation, stream errors and native crashes; they do not automatically
prove a root cause. Detailed logs can contain signed URLs and local paths; redact
them before sharing. Logging only captures events after it was enabled.

The widget can attach diagnostics to an already running player without restarting
it. Future player launches load diagnostics with the playback-settings script.

## Setup or shortcut does not work

Run `Install.cmd -CheckOnly` from a terminal. Python must be 3.12+ with tkinter, Git must be Git for Windows, and mpv/fzf must be discoverable. Restart the terminal after installing prerequisites so PATH changes take effect. The setup supports the default winget locations and ordinary PATH installs. Unusual Git/mpv locations may require PATH changes.

`Launch.cmd` expects `installation.json` created by setup in `%LOCALAPPDATA%\AniWidget`. If Python was moved or upgraded into a different directory, rerun setup. If the .NET compiler is missing, enable/install .NET Framework 4.x before rerunning setup. Setup reports failures instead of silently omitting the backup player adapter.

## Source rate limited / HTTP 429

Wait before retrying. Repeated rapid retries can prolong throttling. Streaming now uses a 30-second cache target and FFmpeg HTTP retries honoring `Retry-After` rather than immediately skipping every rejected segment. Apply new settings with one Reload Stream or a new playback session. Persistent throttling can still exhaust the bounded retries. At 2× speed the player consumes segments faster; 1× can reduce sustained request pressure. A lower resolution can reduce bandwidth if the source offers one.

Try another Source in the dropdown if it has a playable copy, but note that catalogs can share the same host. Increasing cache or repeatedly reloading cannot make a rejecting server supply data. A download may also be throttled partway through.

## HTTP 403 / rejected stream link

The upstream host rejected a request. A fresh search/reload can help when a temporary link expired, but is not guaranteed to help when the source refuses the request. Miruro and backups require provider-specific headers; keep the adapter intact. Do not publish full signed URLs or unredacted logs in an issue.

## No playable sources

A catalog may list an episode even when its embeds are missing or all supported hosts fail. Try a different provider, episode, or supported audio mode. A successful search is not a playback test.

## Audio keeps going while video stalls

Watch the displayed **video buffered ahead** value. It does not include external audio. If video has substantial buffered data, an empty cache may not be the cause. Try Fix Sync at 1×, lower quality, or Reload Stream. An unavailable segment or source-side timestamp issue can remain even with a large cache.

## Audio is out of sync

For a constant offset, adjust Audio Earlier/Later in 0.1-second steps. For increasing drift, try Fix Sync at 1× and lower quality. A separately supplied track may belong to a different edit; delay controls cannot repair a growing duration mismatch.

## Next Episode does not work

If the log repeatedly says `Will reconnect ... error=End of file` before the
first frame, update the widget. Broad reconnect-on-EOF settings can loop on a
completed playlist with an inaccurate response length. The corrected settings
retry HTTP 429 specifically and leave EOF reconnect disabled. Reload Stream also
works from position zero when a stalled initial load has no timestamp yet.

Confirm that the widget's Source matches the backend you want. Miruro history IDs are resolved back to current provider IDs; backups use their own catalog IDs. Switching catalogs requires an exact title match; if it fails, use Search / Play to choose the correct title in the other catalog. The last available episode has no Next target.

## Optional downloads fail

FFmpeg is required. Missing or rejected required video/audio stops a download instead of publishing the partial file as complete. Rejected optional subtitles are reported separately. Streaming remains available by leaving Download complete episode unchecked. Existing saved files do not prove that a later episode or refreshed source is available.

## Intro detection is wrong

Turn off auto-skip and use the manual 90-second button. Subtitle gaps can contain real scenes. ASS, burned-in, inaccessible, or absent subtitles do not provide a supported timeline for the gap heuristic.

## Reporting an issue

Include Windows/Python versions, selected provider, show/season, episode, Sub/Dub, requested quality, and the exact sanitized error. Say whether it affects streaming, download-first, navigation, or controls. Remove personal paths, watch history, cookies, tokens and complete media URLs from diagnostics.
