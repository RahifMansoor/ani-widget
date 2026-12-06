"""Keep widget controls connected to mpv while ani-cli-rs owns the relay."""
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import urllib.request
import widget

BASE = Path(__file__).resolve().parent


def main():
    args = sys.argv[1:]
    session = json.loads(os.environ.get('ANI_WIDGET_RS_SESSION', '{}'))
    if os.environ.get('ANI_WIDGET_RS_REPLACE') == '1':
        try:
            widget.send(['quit'])
        except OSError:
            pass
    flags = os.environ.get('ANI_CLI_PLAYER_FLAGS', '').split()
    flags.append('--script=' + str(BASE / 'playback-settings.lua'))
    # Our cache choices take precedence over the backend's default cache flags.
    args = [arg for arg in args if not arg.startswith(('--cache-secs=', '--demuxer-max-bytes=', '--demuxer-max-back-bytes='))]
    start = float(os.environ.get('ANI_WIDGET_RS_START', '0'))
    if start:
        flags += [f'--start={max(0, start):.3f}']
    player = subprocess.Popen([widget.MPV, *args, *flags])
    if session:
        (BASE / 'playing.txt.subtitle-title').unlink(missing_ok=True)
        (BASE / 'rs-playing.json').write_text(json.dumps(session), encoding='utf-8')
        path = BASE / 'rs-history.json'
        try:
            history = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            history = {}
        history[session['provider']] = session
        path.write_text(json.dumps(history), encoding='utf-8')
        # Fetch a timeline independently; failure must not hold up playback.
        subtitles = [arg.split('=', 1)[1] for arg in args if arg.startswith('--sub-file=')]
        if subtitles:
            def timeline():
                try:
                    url = subtitles[0]
                    if url.startswith(('http://', 'https://')):
                        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
                        with urllib.request.urlopen(req, timeout=10) as response:
                            data = response.read(16 * 1024 * 1024)
                    else:
                        data = Path(url).read_bytes()
                    temp = BASE / 'rs-subtitles.tmp'
                    temp.write_bytes(data)
                    temp.replace(BASE / 'playing.txt.vtt')
                    (BASE / 'playing.txt.subtitle-title').write_text(f"{session['title']} Episode {session['episode']}", encoding='utf-8')
                except (OSError, ValueError):
                    pass
            threading.Thread(target=timeline, daemon=True).start()
    print('ANI_WIDGET_READY', flush=True)
    return player.wait()


if __name__ == '__main__':
    sys.exit(main())
