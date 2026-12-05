# Backends and provider research

This document distinguishes installed functionality from investigations. Results are point-in-time observations from the original December 2026 development session, not an availability guarantee.

## Integrated

| Source in widget | Backend | Notes |
| --- | --- | --- |
| Miruro | Modified ani-cli 5.2.1 | Existing widget hooks; some hosts rejected requests with HTTP 403 or rate-limited later HLS segments with HTTP 429 |
| Anikoto | ani-cli-rs 0.12.0 | Catalog search and episode list worked for AoT; episode 6 stream resolution returned no playable sources |
| Anikoto2 | ani-cli-rs 0.12.0 | Independent catalog; same episode 6 playback test returned no playable sources |

The two Anikoto catalogs may share media hosts. A different catalog does not necessarily mean a different CDN. The adapter keeps ani-cli-rs attached because its loopback HLS relay must remain alive while mpv plays.

Upstream references:

- [ani-cli provider switch to Miruro, PR #1993](https://github.com/pystardust/ani-cli/pull/1993) is already part of the bundled base.
- [Older MegaPlay fallback PR #1941](https://github.com/pystardust/ani-cli/pull/1941) targets the older HiAnime backend; it is not a direct patch for current Miruro.
- [ani-cli-rs architecture](https://vorlie.github.io/ani-cli-rs/development/architecture/) describes provider IDs and the local relay.

## Investigated, not integrated

Implementations in [Curd](https://github.com/Wraient/curd) were inspected to find further candidates. No Curd provider code was copied into this project.

| Candidate | Observed result for AoT episode 6 |
| --- | --- |
| **Animex → Zuna** | Short video+audio decoding tests passed at the start and 10:00; a subtitle request passed; reported duration about 24m23s. Full uninterrupted playback not tested. Strongest candidate for a future adapter. |
| Animex → Yuki | Resolved a media URL but failed decoding/network validation. Not confirmed playable. |
| Ani.pm | Show and episode availability worked; stream-session request was rejected. |
| AniPub | Show/episode records worked, but returned embed URLs did not match the inspected extractor's expected format. Not confirmed playable. |
| Senshi | Episode endpoint returned HTTP 523. |
| AniWaves | Homepage reachable; episode playback not verified. |

Temporary media URLs and session responses are intentionally not committed. An additional backend should not be marked working until an actual media sample with the returned headers plays, and even a short successful sample does not prove full-episode reliability.
