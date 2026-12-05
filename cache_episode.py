"""Download complete video/audio/subtitles, then publish a local episode."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

AGENT = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36'


def cleanup_cache(cache, now=None):
    """Expire app-owned episode folders after 24 hours; retain active playback."""
    cache = Path(cache).resolve()
    if not cache.is_dir():
        return 0
    try:
        import widget
        playing = widget.send(['get_property', 'path'])
    except FileNotFoundError:
        playing = None
    except OSError:
        # If a running player's path cannot be inspected, retry next time.
        return 0
    active = Path(playing).resolve() if playing and not str(playing).startswith(('http:', 'https:')) else None
    cutoff = (time.time() if now is None else now) - 86400
    removed = 0
    for folder in cache.iterdir():
        if not folder.is_dir() or folder.is_symlink() or folder.is_junction():
            continue
        if len(folder.name) != 24 or any(c not in '0123456789abcdef' for c in folder.name):
            continue
        target = folder.resolve()
        if target.parent != cache or (active and active.is_relative_to(target)):
            continue
        try:
            final = target / 'episode.mkv'
            # Completion time controls finished episodes. Partial downloads
            # use the newest file time so a download in progress is retained.
            stamp = final.stat().st_mtime if final.exists() else max(
                [target.stat().st_mtime] + [p.stat().st_mtime for p in target.iterdir()])
            if stamp <= cutoff:
                shutil.rmtree(target)
                removed += 1
        except OSError:
            continue
    return removed


def prepare(env=None):
    env = os.environ if env is None else env
    state = Path(env['ANI_WIDGET_STATE'])
    cache = state.parent / 'cache'
    cache.mkdir(exist_ok=True)
    cleanup_cache(cache)
    # Provider slugs can change; the leading AniList id identifies the show.
    show_id = env.get('ANI_CACHE_ID', '').removeprefix('al:').split(':')[0]
    key = hashlib.sha256('\n'.join([show_id] + [env.get('ANI_CACHE_' + k, '') for k in
                                   ['EPISODE', 'MODE', 'QUALITY']]).encode()).hexdigest()[:24]
    folder = cache / key
    folder.mkdir(exist_ok=True)
    final = folder / 'episode.mkv'
    warning_file = folder / 'warning.txt'
    status_file = state.parent / 'download-status.json'
    title = env['ANI_CACHE_TITLE'] + ' Episode ' + env['ANI_CACHE_EPISODE']

    def status(message, ready=False):
        temp = status_file.with_suffix('.tmp')
        temp.write_text(json.dumps({'title': title, 'message': message, 'ready': ready}), encoding='utf-8')
        temp.replace(status_file)

    def run(args):
        log_path = folder / 'download.log'
        offset = log_path.stat().st_size if log_path.exists() else 0
        with log_path.open('ab') as log:
            result = subprocess.run(args, stdout=log, stderr=log, creationflags=subprocess.CREATE_NO_WINDOW)
        if result.returncode:
            with log_path.open('rb') as log:
                log.seek(offset)
                error = log.read().decode('utf-8', errors='replace')
            if '429' in error:
                raise RuntimeError('Source rate limit (HTTP 429). Wait a few minutes, then retry; current playback was kept.')
            if '403' in error:
                raise RuntimeError('Source rejected a stream link (HTTP 403). Start the episode again to fetch fresh links; current playback was kept.')
            raise RuntimeError('Download failed; current playback was kept. See the download log for details.')

    try:
        if not final.exists():
            warning_file.unlink(missing_ok=True)
            ffmpeg = shutil.which('ffmpeg')
            if not ffmpeg:
                raise RuntimeError('Download first requires ffmpeg.')
            streams = []
            for name, label in [('SUB', 'subtitles'), ('AUDIO', 'audio'), ('VIDEO', 'video')]:
                url = env.get('ANI_CACHE_' + name, '')
                if not url:
                    continue
                status('Downloading complete ' + label + '…')
                target = folder / (label + '.media')
                if name == 'SUB':
                    args = ['curl.exe', '-fL', '-A', AGENT, '--retry', '3', '--max-time', '60']
                    if env.get('ANI_CACHE_REF'):
                        args += ['-e', env['ANI_CACHE_REF']]
                    if env.get('ANI_CACHE_ORIGIN'):
                        args += ['-H', 'Origin: ' + env['ANI_CACHE_ORIGIN']]
                    args += ['-o', str(target), url]
                else:
                    # Use the same media protocol implementation as mpv, without
                    # yt-dlp's separate Python request to inspect the manifest.
                    args = [ffmpeg, '-nostdin', '-y', '-v', 'warning', '-xerror',
                            '-user_agent', AGENT, '-rw_timeout', '30000000',
                            '-reconnect', '1', '-reconnect_streamed', '1',
                            '-reconnect_on_network_error', '1',
                            '-reconnect_on_http_error', '429,500,502,503,504',
                            '-reconnect_delay_max', '30', '-reconnect_max_retries', '8',
                            '-reconnect_delay_total_max', '180', '-respect_retry_after', '1']
                    if '.m3u8' in url.lower():
                        args += ['-extension_picky', '0', '-allowed_extensions', 'ALL',
                                 '-allowed_segment_extensions', 'ALL', '-seg_max_retry', '3']
                    if env.get('ANI_CACHE_REF'):
                        args += ['-referer', env['ANI_CACHE_REF']]
                    if env.get('ANI_CACHE_ORIGIN'):
                        args += ['-headers', 'Origin: ' + env['ANI_CACHE_ORIGIN'] + '\r\n']
                    args += ['-i', url]
                    args += ['-map', '0:a:0'] if name == 'AUDIO' else ['-map', '0:v:0', '-map', '0:a:0?']
                    args += ['-c', 'copy', '-f', 'matroska', str(target)]
                try:
                    run(args)
                except RuntimeError:
                    if name != 'SUB':
                        raise
                    target.unlink(missing_ok=True)
                    warning_file.write_text('Source subtitles unavailable; this download has no subtitles.', encoding='utf-8')
                    continue
                if not target.exists() or not target.stat().st_size:
                    raise RuntimeError('An episode component was not downloaded completely.')
                streams.append((name, target))
            status('Combining downloaded video, audio and subtitles…')
            streams.sort(key=lambda item: ['VIDEO', 'AUDIO', 'SUB'].index(item[0]))
            partial = folder / 'episode.partial.mkv'
            args = [ffmpeg, '-nostdin', '-y', '-v', 'error', '-xerror']
            for _, path in streams:
                args += ['-i', str(path)]
            args += ['-map', '0:v:0']
            audio = next((i for i, (name, _) in enumerate(streams) if name == 'AUDIO'), 0)
            args += ['-map', f'{audio}:a:0' + ('?' if audio == 0 else '')]
            for i, (name, _) in enumerate(streams):
                if name == 'SUB':
                    args += ['-map', f'{i}:s:0']
            args += ['-c', 'copy', str(partial)]
            run(args)
            partial.replace(final)
            # The final MKV contains all tracks; keep the subtitle timeline for detection.
            for name, path in streams:
                if name != 'SUB':
                    path.unlink(missing_ok=True)
        subtitle = folder / 'subtitles.media'
        if subtitle.exists():
            shutil.copyfile(subtitle, str(state) + '.vtt')
            Path(str(state) + '.subtitle-title').write_text(title, encoding='utf-8')
        warning = warning_file.read_text(encoding='utf-8') if warning_file.exists() else ''
        status('Episode downloaded. ' + warning if warning else 'Complete episode downloaded — local playback ready.', True)
        return final
    except Exception as exc:
        status(str(exc))
        raise


if __name__ == '__main__':
    try:
        print(prepare().as_posix())
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
