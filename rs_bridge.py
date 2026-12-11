"""Provider selection and episode navigation for the ani-cli-rs backend."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

BASE = Path(__file__).resolve().parent
EXE = BASE / 'ani-cli-rs.exe'


def query_json(command, provider, *args):
    result = subprocess.run([str(EXE), command, '--provider', provider, '--json', *args],
                            capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=90)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or 'Provider request failed. Try the other catalog.')
    return json.loads(result.stdout)


def next_available(episodes, current):
    episodes = [str(ep) for ep in episodes]
    if current not in episodes or episodes.index(current) + 1 >= len(episodes):
        raise ValueError('No next episode available.')
    return episodes[episodes.index(current) + 1]


def pick_show(results):
    if not results:
        raise ValueError('No results from this provider. Try another catalog.')
    for index, result in enumerate(results, 1):
        print(f"{index:2}. {result['name']} ({result.get('episodes', '?')} episodes)")
    choice = input('Choose show number: ').strip()
    if not choice.isdecimal() or not 1 <= int(choice) <= len(results):
        raise ValueError('Invalid show selection.')
    return results[int(choice) - 1]


def run(options):
    provider = options.provider
    session = None
    history_path = BASE / 'rs-history.json'
    if getattr(options, 'show_id', ''):
        session = dict(provider=provider, id=options.show_id, title=options.title,
                       episode=options.episode, mode=options.mode, quality=options.quality)
    elif options.resume:
        history = json.loads(history_path.read_text(encoding='utf-8')) if history_path.exists() else {}
        session = history.get(provider)
        if not session:
            raise ValueError('No watch history for this provider yet. Use Search / Play first.')
    elif options.action:
        path = BASE / 'rs-playing.json'
        saved = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
        if saved.get('provider') == provider and saved.get('title') == options.title:
            session = saved
    if session:
        show = {'id': session['id'], 'name': session['title']}
        mode, quality = session['mode'], session['quality']
    else:
        mode, quality = options.mode, options.quality
        title = options.title if options.action else (options.query or input('Search anime: ').strip())
        results = query_json('search', provider, title, '--mode', mode)
        if options.action:
            exact = [item for item in results if item['name'].casefold() == title.casefold()]
            if len(exact) != 1:
                raise ValueError('Select this show with Search / Play on the new provider first.')
            show = exact[0]
        else:
            show = pick_show(results)
    episodes = [str(ep) for ep in query_json('episodes', provider, show['id'], '--mode', mode)]
    if options.resume or options.action == 'next':
        selected = [next_available(episodes, session['episode'] if options.resume else options.episode)]
    elif options.action == 'reload':
        selected = [options.episode]
    else:
        value = options.episode or input('Episode (' + ', '.join(episodes[:8]) + '…): ').strip()
        if '-' in value:
            first, last = value.split('-', 1)
            if first not in episodes or last not in episodes or episodes.index(first) > episodes.index(last):
                raise ValueError('Invalid episode range.')
            selected = episodes[episodes.index(first):episodes.index(last) + 1]
        else:
            selected = [value]
    for episode in selected:
        if episode not in episodes:
            raise ValueError('That episode is unavailable on this provider.')
        state = dict(provider=provider, id=show['id'], title=show['name'], episode=episode, mode=mode, quality=quality)
        env = os.environ.copy()
        env['ANI_CLI_PLAYER'] = str(BASE / 'rs-player.exe')
        env['ANI_WIDGET_RS_SESSION'] = json.dumps(state)
        env['ANI_WIDGET_PROVIDER'] = provider
        env['ANI_WIDGET_RS_REPLACE'] = '1'
        env['ANI_WIDGET_RS_START'] = str(options.start if options.action == 'reload' else 0)
        # The process must remain attached: ani-cli-rs owns its local HLS relay.
        result = subprocess.run([str(EXE), 'play', '--provider', provider, show['id'], episode,
                                 '--title', show['name'], '--mode', mode, '--quality', quality, '--no-detach'], env=env)
        if result.returncode:
            raise RuntimeError(f'{provider} playback failed (code {result.returncode}). Try another provider.')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--provider', choices=['anikoto', 'anikoto2'], required=True)
    parser.add_argument('--query', default='')
    parser.add_argument('--title', default='')
    parser.add_argument('--episode', default='')
    parser.add_argument('--mode', choices=['sub', 'dub'], default='sub')
    parser.add_argument('--quality', default='best')
    parser.add_argument('--resume', action='store_true')
    parser.add_argument('--action', choices=['next', 'reload'])
    parser.add_argument('--start', type=float, default=0)
    parser.add_argument('--show-id', default='')
    try:
        run(parser.parse_args())
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
