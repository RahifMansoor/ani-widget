import ctypes
import json
import math
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time
import watch_history
import tkinter as tk
from tkinter import ttk, messagebox

BASE = Path(__file__).resolve().parent
PROGRAM_FILES = Path(os.environ.get('ProgramFiles', r'C:\Program Files'))
git_exe = shutil.which('git')
git_root = Path(git_exe).resolve().parent.parent if git_exe else PROGRAM_FILES / 'Git'
BASH = str(git_root / 'bin' / 'bash.exe')
MPV = shutil.which('mpv') or str(PROGRAM_FILES / 'MPV Player' / 'mpv.exe')
PIPE = r'\\.\pipe\ani-widget-mpv'
TITLE = 'Ani Widget'

def subtitle_gaps(text):
    def seconds(value):
        parts = value.replace(',', '.').split(':')
        return sum(float(part) * 60 ** i for i, part in enumerate(reversed(parts)))
    stamp = r'(\d{1,3}:\d{2}(?::\d{2})?[.,]\d+)'
    intervals = sorted((seconds(a), seconds(b)) for a, b in re.findall(stamp + r'\s*-->\s*' + stamp, text))
    gaps, end = [], 0.0
    for start, stop in intervals:
        if 85 <= start - end <= 100 and end < 900:
            gaps.append((end, start))
        end = max(end, stop)
    return gaps

def environment():
    env = os.environ.copy()
    BASE.joinpath('logs').mkdir(exist_ok=True)
    extra = [str(PROGRAM_FILES / 'fzf' / 'bin'), str(Path(MPV).parent),
             str(git_root / 'usr' / 'bin'), r'C:\ffmpeg\bin']
    env['PATH'] = os.pathsep.join(extra + [env.get('PATH', '')])
    # ani-cli invokes this as a shell command; PATH supplies the full location.
    env['ANI_CLI_PLAYER'] = 'mpv.exe'
    env['ANI_CLI_PLAYER_FLAGS'] = ('--input-ipc-server=' + PIPE +
        ' --hwdec=auto --video-sync=audio --framedrop=vo'
        ' --cache=yes --cache-pause=yes --cache-pause-wait=5 --cache-pause-initial=yes --cache-secs=30'
        ' --no-terminal'
        ' --demuxer-readahead-secs=30 --demuxer-max-bytes=128MiB --network-timeout=30'
        # Retry HTTP 429 only. Broad reconnect-on-EOF loops on some complete
        # playlists and prevents playback from starting.
        ' --curl-enabled=no'
        ' --stream-lavf-o=reconnect=0,reconnect_streamed=0,reconnect_on_network_error=0,reconnect_on_http_error=429,reconnect_delay_max=30,reconnect_max_retries=8,reconnect_delay_total_max=180,respect_retry_after=1'
        ' --demuxer-lavf-o=seg_max_retry=3,http_persistent=0,http_multiple=0,extension_picky=0,allowed_extensions=ALL,allowed_segment_extensions=ALL')
    env['ANI_WIDGET_DOWNLOAD_FIRST'] = '0'
    env['ANI_WIDGET_STATE'] = BASE.joinpath('playing.txt').as_posix()
    env['ANI_WIDGET_PROVIDER'] = 'Miruro'
    env['ANI_WIDGET_PLAYBACK_SCRIPT'] = BASE.joinpath('playback-settings.lua').as_posix()
    python = Path(sys.executable)
    if python.name.lower() == 'pythonw.exe':
        python = python.with_name('python.exe')
    env['ANI_WIDGET_PYTHON'] = python.as_posix()
    env['ANI_WIDGET_SCRIPT'] = BASE.joinpath('widget.py').as_posix()
    env['ANI_WIDGET_CACHE_SCRIPT'] = BASE.joinpath('cache_episode.py').as_posix()
    return env

def cli_args(query, episode, quality, dub, resume=False):
    args = ['sh', BASE.joinpath('ani-cli').as_posix(), '-q', quality]
    if dub:
        args.append('--dub')
    if resume:
        args.append('-c')
    elif query.strip():
        args.append(query.strip())
    if episode.strip():
        if not re.fullmatch(r'[1-9]\d*(?:-[1-9]\d*)?', episode.strip()):
            raise ValueError('Enter an episode number or range, such as 1 or 1-3.')
        args.extend(['-e', episode.strip()])
    return args

def send(command):
    with open(PIPE, 'r+b', buffering=0) as pipe:
        pipe.write((json.dumps({'command': command, 'request_id': 1}) + '\n').encode())
        # Keep the connection open until mpv has processed this command.
        response = b''
        while True:
            byte = pipe.read(1)
            if not byte:
                return
            response += byte
            if byte == b'\n':
                result = json.loads(response)
                response = b''
                if result.get('request_id') == 1:
                    if result.get('error') != 'success':
                        raise OSError(result.get('error'))
                    return result.get('data')


def playback_settings():
    try:
        saved = json.loads(BASE.joinpath('playback-settings.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        saved = {}
    if not isinstance(saved, dict):
        return {}
    return {name: value for name, value in saved.items()
            if name in ('speed', 'volume') and type(value) in (int, float)
            and math.isfinite(value) and
            (0.01 <= value <= 100 if name == 'speed' else 0 <= value <= 1000)}


def playback_flags():
    saved = playback_settings()
    return [f'--{name}={saved[name]:g}' for name in ('speed', 'volume') if name in saved]


def close_player():
    # Capture the live values before quitting. Wait for the old IPC server to
    # disappear before publishing them so shutdown cannot overwrite the snapshot
    # and the next player cannot accidentally connect to the previous process.
    saved = playback_settings()
    connected = False
    for name in ('speed', 'volume'):
        try:
            value = send(['get_property', name])
            if type(value) in (int, float) and math.isfinite(value):
                saved[name] = value
                connected = True
        except OSError:
            pass
    try:
        send(['quit'])
    except OSError:
        pass
    if connected:
        deadline = time.monotonic() + 10
        while True:
            try:
                if send(['get_property', 'mpv-version']) is None:
                    break
            except OSError:
                break
            if time.monotonic() >= deadline:
                raise OSError('Previous player is still closing. Try Next Episode again.')
            time.sleep(0.05)
        BASE.joinpath('playback-settings.json').write_text(json.dumps(saved), encoding='utf-8')

class Widget:
    def __init__(self, root):
        self.root = root
        root.title(TITLE)
        root.geometry('440x950')
        root.resizable(False, False)
        root.configure(bg='#141824')
        style = ttk.Style()
        style.theme_use('clam')
        style.configure('TFrame', background='#141824')
        style.configure('TLabel', background='#141824', foreground='#e8eaf1', font=('Segoe UI', 10))
        style.configure('TButton', font=('Segoe UI', 10), padding=7)
        frame = ttk.Frame(root, padding=18)
        frame.pack(fill='both', expand=True)
        ttk.Label(frame, text='ANI  /  watch & control', font=('Segoe UI', 17, 'bold')).pack(anchor='w')
        ttk.Label(frame, text='Launch anytime: Ctrl + Alt + A').pack(anchor='w', pady=(3, 14))
        provider_row = ttk.Frame(frame)
        provider_row.pack(fill='x', pady=(0, 8))
        ttk.Label(provider_row, text='Source').pack(side='left', padx=(0, 10))
        try:
            saved_provider = json.loads(BASE.joinpath('provider-preference.json').read_text(encoding='utf-8')).get('provider', 'Miruro')
        except (OSError, ValueError):
            saved_provider = 'Miruro'
        self.provider = tk.StringVar(value=saved_provider if saved_provider in ['Miruro', 'Anikoto', 'Anikoto2'] else 'Miruro')
        provider_picker = ttk.Combobox(provider_row, textvariable=self.provider, values=['Miruro', 'Anikoto', 'Anikoto2'], state='readonly', width=22)
        provider_picker.pack(side='left')
        provider_picker.bind('<<ComboboxSelected>>', lambda event: BASE.joinpath('provider-preference.json').write_text(json.dumps({'provider': self.provider.get()}), encoding='utf-8'))
        self.query = tk.StringVar()
        entry = ttk.Entry(frame, textvariable=self.query, font=('Segoe UI', 12))
        entry.pack(fill='x')
        entry.focus_set()
        ttk.Label(frame, text='Anime title — leave empty to browse').pack(anchor='w', pady=(3, 10))
        row = ttk.Frame(frame)
        row.pack(fill='x')
        self.episode = tk.StringVar()
        self.quality = tk.StringVar(value='best')
        self.audio = tk.StringVar(value='Sub')
        ttk.Entry(row, textvariable=self.episode, width=9).pack(side='left')
        ttk.Combobox(row, textvariable=self.quality, values=['best', '1080', '720', '480'], state='readonly', width=9).pack(side='left', padx=10)
        ttk.Combobox(row, textvariable=self.audio, values=['Sub', 'Dub'], state='readonly', width=7).pack(side='left')
        ttk.Label(frame, text='Episode (optional)       Quality                 Audio').pack(anchor='w', pady=(3, 10))
        self.buttons(frame, [('Search / Play', lambda: self.launch()), ('Continue', lambda: self.launch(True)), ('History', self.open_history)])
        self.download_first = tk.BooleanVar(value=False)
        tk.Checkbutton(frame, text='Download complete episode before playing', variable=self.download_first, bg='#141824', fg='#e8eaf1', selectcolor='#141824', activebackground='#141824', activeforeground='white').pack(anchor='w')
        self.download_info = tk.StringVar(value='Streaming: 30s / 128 MiB cache; rate-limit backoff')
        ttk.Label(frame, textvariable=self.download_info, wraplength=375, font=('Segoe UI', 9)).pack(anchor='w')
        self.now_playing = tk.StringVar(value='Nothing playing')
        ttk.Label(frame, textvariable=self.now_playing, wraplength=375, font=('Segoe UI', 11, 'bold')).pack(anchor='w', pady=(10, 2))
        self.buffer_info = tk.StringVar(value='Video buffer: waiting for playback')
        ttk.Label(frame, textvariable=self.buffer_info, font=('Segoe UI', 9)).pack(anchor='w')
        self.buttons(frame, [('Next Episode ▶', self.next_episode), ('Reload Stream', lambda: self.next_episode(reload=True))])
        try:
            preferences = json.loads(BASE.joinpath('widget-preferences.json').read_text(encoding='utf-8'))
            saved_auto_next = isinstance(preferences, dict) and preferences.get('auto_next') is True
        except (OSError, ValueError):
            saved_auto_next = False
        self.auto_next = tk.BooleanVar(value=saved_auto_next)
        tk.Checkbutton(frame, text='Auto-play next episode with 1 minute left', variable=self.auto_next,
                       command=self.save_preferences, bg='#141824', fg='#e8eaf1', selectcolor='#141824',
                       activebackground='#141824', activeforeground='white').pack(anchor='w')
        self.navigation_pending = False
        self.navigation_from = None
        self.navigation_reload = False
        self.auto_next_attempted = set()
        self.intro_row = ttk.Frame(frame, height=40)
        self.intro_row.pack(fill='x', pady=2)
        self.intro_row.pack_propagate(False)
        self.skip_intro_button = ttk.Button(self.intro_row, text='Skip Intro (+1:30)', command=self.skip_intro)
        self.auto_intro = tk.BooleanVar(value=True)
        tk.Checkbutton(frame, text='Auto-skip intro (1:25; leave title card)', variable=self.auto_intro, bg='#141824', fg='#e8eaf1', selectcolor='#141824', activebackground='#141824', activeforeground='white').pack(anchor='w')
        self.intro_info = tk.StringVar(value='Intro detection: waiting for subtitles')
        ttk.Label(frame, textvariable=self.intro_info, wraplength=375, font=('Segoe UI', 9)).pack(anchor='w')
        self.skipped_intros = set()
        self.subtitle_cache = (None, [])
        self.player_title = None
        self.next_process = None
        self.poll_busy = False
        ttk.Label(frame, text='PLAYER CONTROLS', font=('Segoe UI', 9, 'bold')).pack(anchor='w', pady=(15, 5))
        self.buttons(frame, [('−10 sec', lambda: self.control(['seek', -10, 'relative'])), ('Play / Pause', lambda: self.control(['cycle', 'pause'])), ('+10 sec', lambda: self.control(['seek', 10, 'relative']))])
        self.buttons(frame, [('Volume −', lambda: self.control(['add', 'volume', -5])), ('Volume +', lambda: self.control(['add', 'volume', 5])), ('Mute', lambda: self.control(['cycle', 'mute']))])
        self.buttons(frame, [('Audio Earlier', lambda: self.adjust_audio(-0.1)), ('Reset Audio', lambda: self.adjust_audio(reset=True)), ('Audio Later', lambda: self.adjust_audio(0.1))])
        self.buttons(frame, [('Subtitles', lambda: self.control(['cycle', 'sub-visibility'])), ('Fullscreen', lambda: self.control(['cycle', 'fullscreen'])), ('Stop', lambda: self.control(['quit']))])
        self.buttons(frame, [('Slower −0.25×', lambda: self.speed(-0.25)), ('Reset 1×', lambda: self.speed(reset=True)), ('Faster +0.25×', lambda: self.speed(0.25))])
        self.buttons(frame, [('Fix Sync (reset to 1×)', self.fix_sync), ('Open Downloads', self.open_downloads)])
        self.pinned = tk.BooleanVar(value=True)
        tk.Checkbutton(frame, text='Keep widget on top', variable=self.pinned, command=lambda: root.attributes('-topmost', self.pinned.get()), bg='#141824', fg='#e8eaf1', selectcolor='#141824', activebackground='#141824', activeforeground='white').pack(anchor='w', pady=(8, 0))
        self.status = tk.StringVar(value='Ready. Choose a title to begin.')
        ttk.Label(frame, textvariable=self.status, wraplength=360, font=('Segoe UI', 9)).pack(anchor='w', pady=(5, 0))
        root.attributes('-topmost', True)
        root.bind('<Return>', lambda event: self.launch())
        root.after(500, self.poll_player)
        root.after(2000, self.expire_downloads)

    def expire_downloads(self):
        def clean():
            from cache_episode import cleanup_cache
            cleanup_cache(BASE / 'cache')
        threading.Thread(target=clean, daemon=True).start()
        self.root.after(3600000, self.expire_downloads)

    def open_history(self):
        existing = getattr(self, 'history_window', None)
        if existing and existing.winfo_exists():
            existing.lift()
            return
        window = self.history_window = tk.Toplevel(self.root)
        window.title('Episode Watch History')
        window.geometry('1000x440')
        window.minsize(720, 300)
        frame = ttk.Frame(window, padding=12)
        frame.pack(fill='both', expand=True)
        ttk.Label(frame, text='Select an episode to resume. Viewed time excludes large seeks and counts rewatched sections once.').pack(anchor='w', pady=(0, 8))
        columns = ('title', 'episode', 'source', 'position', 'viewed', 'updated')
        tree = ttk.Treeview(frame, columns=columns, show='headings', selectmode='browse')
        for column, label, width in zip(columns, ['Anime', 'Episode', 'Source / audio', 'Resume / duration', 'Viewed', 'Last watched'], [280, 65, 120, 140, 140, 140]):
            tree.heading(column, text=label)
            tree.column(column, width=width, minwidth=50, stretch=column == 'title')
        scrollbar = ttk.Scrollbar(frame, orient='vertical', command=tree.yview)
        tree.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side='right', fill='y')
        tree.pack(fill='both', expand=True)
        records = {}
        info = tk.StringVar()
        ttk.Label(frame, textvariable=info).pack(anchor='w', pady=5)
        timer = [None]
        def refresh():
            selected = tree.selection()
            tree.delete(*tree.get_children())
            records.clear()
            for entry in watch_history.load_entries(BASE):
                key = json.dumps([entry.get('provider'), entry['title'], entry['episode'], entry.get('mode')])
                records[key] = entry
                updated = time.strftime('%b %d %H:%M', time.localtime(entry['updated_at']))
                tree.insert('', 'end', iid=key, values=(entry['title'], entry['episode'],
                    f"{entry.get('provider', '?')} / {entry.get('mode', 'sub')}",
                    f"{watch_history.timestamp(entry['position'])} / {watch_history.timestamp(entry['duration'])}",
                    f"{watch_history.timestamp(entry['watched_seconds'])} ({watch_history.viewed_percent(entry)}%)", updated))
            if selected and selected[0] in records:
                tree.selection_set(selected[0])
            info.set(f'{len(records)} episode(s). Progress saves every 5 seconds and on pause/close.' if records else 'No progress yet. Start an episode; older sessions did not record timestamps.')
            timer[0] = window.after(5000, refresh)
        def resume():
            selected = tree.selection()
            if selected:
                self.resume_history(records[selected[0]])
        self.buttons(frame, [('Resume Selected', resume), ('Close', lambda: close())])
        tree.bind('<Double-1>', lambda event: resume())
        def close():
            if timer[0]:
                window.after_cancel(timer[0])
            window.destroy()
        window.protocol('WM_DELETE_WINDOW', close)
        refresh()

    def resume_history(self, entry):
        if self.navigation_pending:
            self.status.set('A stream is already loading.')
            return
        try:
            if not entry.get('id'):
                raise ValueError('This entry has no source ID. Select its show with Search / Play first.')
            provider = entry.get('provider', 'Miruro')
            mode, quality = entry.get('mode', 'sub'), entry.get('quality', 'best')
            start = max(0, entry['position'] - 2)
            env = environment()
            if provider.lower() == 'miruro':
                env.update(ANI_CLI_DEFAULT_SOURCE='widget_reload', ANI_WIDGET_ID=entry['id'],
                           ANI_WIDGET_TITLE=entry['title'], ANI_WIDGET_EPISODE=entry['episode'],
                           ANI_CLI_MODE=mode, ANI_CLI_QUALITY=quality, ANI_WIDGET_REPLACE='1')
                env['ANI_CLI_PLAYER_FLAGS'] += f' --start={start:.3f}'
                args = [BASH, '-c', shlex.join(['sh', BASE.joinpath('ani-cli').as_posix(), '--exit-after-play'])]
            elif provider.lower() in ('anikoto', 'anikoto2'):
                args = [env['ANI_WIDGET_PYTHON'], str(BASE / 'rs_bridge.py'), '--provider', provider.lower(),
                        '--action', 'reload', '--show-id', entry['id'], '--title', entry['title'],
                        '--episode', entry['episode'], '--mode', mode, '--quality', quality, '--start', str(start)]
            else:
                raise ValueError('The saved provider is not supported.')
            with BASE.joinpath('next-episode.log').open('w', encoding='utf-8') as log:
                self.next_process = subprocess.Popen(args, env=env, cwd=BASE, stdout=log, stderr=log, creationflags=subprocess.CREATE_NO_WINDOW)
            self.provider.set('Miruro' if provider.lower() == 'miruro' else provider.capitalize())
            self.navigation_pending = self.stream_loading = True
            self.navigation_from = getattr(self, 'player_title', None)
            self.navigation_reload = True
            self.status.set(f"Resuming {entry['title']} episode {entry['episode']} at {watch_history.timestamp(start)}…")
        except (OSError, ValueError, KeyError) as exc:
            self.status.set(str(exc))

    def save_preferences(self):
        try:
            BASE.joinpath('widget-preferences.json').write_text(
                json.dumps({'auto_next': self.auto_next.get()}), encoding='utf-8')
        except OSError:
            self.status.set('Could not save auto-play preference.')

    def check_auto_next(self):
        # Only the Tk thread starts navigation. A worker publishes one complete sample.
        title, position, duration, paused = getattr(self, 'pending_auto_next', (None, None, None, True))
        if (not self.auto_next.get() or self.navigation_pending or paused
                or title in self.auto_next_attempted or not title
                or not re.fullmatch(r'.+ Episode \d+(?:\.\d+)?', title)):
            return
        if (isinstance(position, (int, float)) and isinstance(duration, (int, float))
                and duration > 60 and 0 < duration - position <= 60):
            # One automatic attempt per episode, including provider failures/final episodes.
            self.auto_next_attempted.add(title)
            self.next_episode(expected_title=title)

    def confirm_navigation(self):
        if self.navigation_pending and not getattr(self, 'stream_loading', False):
            sample_title = getattr(self, 'pending_auto_next', (None,))[0]
            if sample_title and (self.navigation_reload or sample_title != self.navigation_from):
                self.navigation_pending = False

    def poll_player(self):
        try:
            download = json.loads(BASE.joinpath('download-status.json').read_text(encoding='utf-8'))
            if self.download_first.get():
                self.download_info.set(download['message'])
        except (OSError, ValueError, KeyError):
            pass
        if not self.download_first.get():
            self.download_info.set('Streaming: 30s / 128 MiB cache; rate-limit backoff')
        if getattr(self, 'sync_result', None):
            self.status.set(self.sync_result)
            self.sync_result = None
        if not self.poll_busy:
            self.poll_busy = True
            def read():
                try:
                    title = send(['get_property', 'media-title'])
                    position = send(['get_property', 'time-pos'])
                    delay = send(['get_property', 'sub-delay']) or 0
                    buffered = send(['get_property', 'demuxer-cache-duration'])
                    buffering = send(['get_property', 'paused-for-cache'])
                    duration = send(['get_property', 'duration'])
                    paused = send(['get_property', 'pause'])
                    current_title = send(['get_property', 'media-title'])
                    try:
                        tracking = send(['get_property', 'user-data/ani-widget-history'])
                    except OSError:
                        tracking = False
                    if not tracking and title and BASE.joinpath('watch-history.lua').is_file():
                        send(['load-script', str(BASE / 'watch-history.lua')])
                    try:
                        diagnostics = send(['get_property', 'user-data/ani-widget-diagnostics'])
                    except OSError:
                        diagnostics = False
                    if not diagnostics and title and BASE.joinpath('player-diagnostics.lua').is_file():
                        BASE.joinpath('logs').mkdir(exist_ok=True)
                        send(['load-script', str(BASE / 'player-diagnostics.lua')])
                    auto_sample = (title, position, duration, paused or buffering) if current_title == title else (None, None, None, True)
                except OSError:
                    title = None
                    position, delay = None, 0
                    buffered, buffering = None, False
                    auto_sample = (None, None, None, True)
                self.pending_title = title
                self.pending_position = position
                self.pending_delay = delay
                self.pending_buffer = (buffered, buffering)
                self.pending_auto_next = auto_sample
                self.poll_busy = False
            threading.Thread(target=read, daemon=True).start()
        self.player_title = getattr(self, 'pending_title', None)
        last = watch_history.last_episode(BASE) if not self.player_title else None
        self.now_playing.set(self.player_title or (f"Last played: {last['title']} Episode {last['episode']}" if last else 'Nothing playing'))
        buffered, buffering = getattr(self, 'pending_buffer', (None, False))
        self.buffer_info.set(('Buffering… ' if buffering else '') + f'Video buffered ahead: {buffered:.0f}s' if buffered is not None else 'Video buffer: unavailable')
        self.update_intro_button(self.player_title)
        self.check_intro()
        if self.next_process and getattr(self, 'stream_loading', False):
            try:
                if 'ANI_WIDGET_READY' in BASE.joinpath('next-episode.log').read_text(encoding='utf-8', errors='replace'):
                    self.stream_loading = False
                    self.status.set('Stream ready.')
            except OSError:
                pass
        if self.next_process and self.next_process.poll() is not None:
            code = self.next_process.returncode
            self.next_process = None
            self.stream_loading = False
            if code:
                log = BASE.joinpath('next-episode.log').read_text(encoding='utf-8', errors='replace')
                self.status.set('No next episode available.' if 'No next episode available' in log else 'Could not start next episode. See next-episode.log.')
                self.navigation_pending = False
            elif not self.player_title:
                self.navigation_pending = False
        self.confirm_navigation()
        self.check_auto_next()
        self.root.after(1000, self.poll_player)

    def check_intro(self):
        if not self.player_title:
            self.intro_info.set('Intro detection: waiting for playback')
            return
        try:
            path = BASE / 'playing.txt.vtt'
            title = (BASE / 'playing.txt.subtitle-title').read_text(encoding='utf-8')
            if title != self.player_title:
                raise ValueError('Different episode')
            key = (title, path.stat().st_mtime_ns)
            if self.subtitle_cache[0] != key:
                self.subtitle_cache = (key, subtitle_gaps(path.read_text(encoding='utf-8-sig', errors='replace')))
            gaps = self.subtitle_cache[1]
            self.intro_info.set(f'Intro detection: {len(gaps)} possible gap(s)' if self.auto_intro.get() else 'Automatic intro skipping is off')
            position = getattr(self, 'pending_position', None)
            delay = getattr(self, 'pending_delay', 0)
            if position is None or not self.auto_intro.get():
                return
            for start, end in gaps:
                marker = (title, start, end)
                # Skip at most 1:25 from the gap's start, preserving its last
                # five seconds for title cards even when the gap is shorter.
                target = min(start + 85, end - 5) + delay
                if start + delay <= position < target - 1 and marker not in self.skipped_intros:
                    send(['seek', target, 'absolute+exact'])
                    self.skipped_intros.add(marker)
                    self.status.set('Auto-skipped intro; left time for the title card.')
                    break
        except (OSError, ValueError):
            self.intro_info.set('Intro detection unavailable — manual skip works')

    def update_intro_button(self, title):
        if title and re.fullmatch(r'.+ Episode \d+(?:\.\d+)?', title):
            self.skip_intro_button.pack(fill='x', expand=True, padx=2)
        else:
            self.skip_intro_button.pack_forget()

    def skip_intro(self):
        try:
            send(['seek', 90, 'relative+exact'])
            self.status.set('Skipped forward 1:30.')
        except OSError:
            self.status.set('No active player. Start an episode first.')

    def next_episode(self, reload=False, expected_title=None):
        # This reservation survives READY (printed before mpv actually starts), so
        # clicks and stale polling results cannot launch the same transition twice.
        if self.navigation_pending:
            self.status.set('A stream is already loading.')
            return
        self.navigation_pending = True
        started = False
        try:
            started = self.start_next_episode(reload, expected_title)
        finally:
            if not started:
                self.navigation_pending = False

    def start_next_episode(self, reload=False, expected_title=None):
        try:
            cached = None
            try:
                title = send(['get_property', 'media-title'])
            except OSError:
                title = None
            if not title and expected_title is None:
                cached = watch_history.last_episode(BASE)
                if cached:
                    title = f"{cached['title']} Episode {cached['episode']}"
            if expected_title is not None and title != expected_title:
                return
            match = re.fullmatch(r'(.+) Episode (\d+(?:\.\d+)?)', title or '')
            if not match:
                raise ValueError('Start an ani-cli episode first.')
            anime_title, episode = match.groups()
            self.navigation_from = title
            self.navigation_reload = reload
            if self.provider.get() != 'Miruro':
                if self.download_first.get():
                    raise ValueError('Backup providers currently support streaming. Uncheck Download complete episode.')
                env = environment()
                args = [env['ANI_WIDGET_PYTHON'], str(BASE / 'rs_bridge.py'), '--provider', self.provider.get().lower(),
                        '--action', 'reload' if reload else 'next', '--title', anime_title, '--episode', episode,
                        '--mode', self.audio.get().lower(), '--quality', self.quality.get()]
                if cached and cached.get('provider', '').lower() == self.provider.get().lower() and cached.get('id'):
                    args += ['--show-id', cached['id']]
                if reload:
                    position = cached.get('position', 0) if cached else send(['get_property', 'time-pos'])
                    args += ['--start', str(max(0, float(position or 0) - 2))]
                with BASE.joinpath('next-episode.log').open('w', encoding='utf-8') as log:
                    self.next_process = subprocess.Popen(args, env=env, cwd=BASE, stdout=log, stderr=log, creationflags=subprocess.CREATE_NO_WINDOW)
                self.stream_loading = True
                if not reload:
                    self.auto_next_attempted.add(title)
                self.status.set(f'Loading from {self.provider.get()}…')
                return True
            try:
                if cached and cached.get('provider', '').lower() == 'miruro' and cached.get('id'):
                    anime_id, saved_title, saved_ep, mode, quality = (cached['id'], cached['title'], cached['episode'], cached.get('mode', 'sub'), cached.get('quality', 'best'))
                else:
                    anime_id, saved_title, saved_ep, mode, quality = BASE.joinpath('playing.txt').read_text(encoding='utf-8').splitlines()[:5]
                if saved_title != anime_title or saved_ep != episode:
                    raise ValueError()
            except (OSError, ValueError):
                history = Path(os.environ.get('ANI_CLI_HIST_DIR', Path.home() / '.local/state/ani-cli')) / 'ani-hsts'
                rows = [line.split('\t') for line in history.read_text(encoding='utf-8').splitlines()]
                matches = [row for row in rows if len(row) >= 3 and row[2] == anime_title]
                if not matches:
                    raise ValueError('Start a new episode from this widget to enable Next Episode.')
                anime_id = matches[-1][1]
                mode, quality = self.audio.get().lower(), self.quality.get()
            env = environment()
            env['ANI_WIDGET_DOWNLOAD_FIRST'] = '1' if self.download_first.get() else '0'
            env.update(ANI_CLI_DEFAULT_SOURCE='widget_reload' if reload else 'widget_next', ANI_WIDGET_ID=anime_id,
                       ANI_WIDGET_TITLE=anime_title, ANI_WIDGET_EPISODE=episode,
                       ANI_CLI_MODE=mode, ANI_CLI_QUALITY=quality,
                       ANI_WIDGET_REPLACE='1',
                       ANI_WIDGET_SCRIPT=BASE.joinpath('widget.py').as_posix())
            if reload:
                position = cached.get('position', 0) if cached else send(['get_property', 'time-pos'])
                if position is None:
                    position = 0  # A stalled initial load has no timestamp yet.
                env['ANI_CLI_PLAYER_FLAGS'] += f' --start={max(0, float(position) - 2):.3f}'
                self.auto_intro.set(False)
            with BASE.joinpath('next-episode.log').open('w', encoding='utf-8') as log:
                self.next_process = subprocess.Popen([BASH, '-c', shlex.join(['sh', BASE.joinpath('ani-cli').as_posix(), '--exit-after-play'])], env=env, cwd=BASE, stdout=log, stderr=log, creationflags=subprocess.CREATE_NO_WINDOW)
            self.next_from = title
            self.stream_loading = True
            if not reload:
                self.auto_next_attempted.add(title)
            self.status.set('Refreshing stream links; preserving speed and volume…' if reload else 'Loading next episode…')
            return True
        except (OSError, ValueError) as exc:
            self.status.set(str(exc))

    def buttons(self, parent, buttons):
        row = ttk.Frame(parent)
        row.pack(fill='x', pady=2)
        for label, callback in buttons:
            ttk.Button(row, text=label, command=callback).pack(side='left', fill='x', expand=True, padx=2)

    def launch(self, resume=False):
        try:
            if self.provider.get() != 'Miruro':
                if self.download_first.get():
                    raise ValueError('Backup providers currently support streaming. Uncheck Download complete episode.')
                # Reuse validation for episode numbers/ranges.
                cli_args(self.query.get(), self.episode.get(), self.quality.get(), self.audio.get() == 'Dub')
                env = environment()
                args = [env['ANI_WIDGET_PYTHON'], BASE.joinpath('rs_bridge.py').as_posix(), '--provider', self.provider.get().lower(),
                        '--query', self.query.get(), '--episode', self.episode.get(), '--mode', self.audio.get().lower(), '--quality', self.quality.get()]
                if resume:
                    args.append('--resume')
                command = shlex.join(args) + '; rc=$?; printf "\nSession ended (code %s). Press Enter to close." "$rc"; read -r ignored'
                subprocess.Popen([BASH, '-c', command], env=env, cwd=BASE, creationflags=subprocess.CREATE_NEW_CONSOLE)
                self.status.set(f'Choose a show and episode in the {self.provider.get()} terminal.')
                return
            args = cli_args(self.query.get(), self.episode.get(), self.quality.get(), self.audio.get() == 'Dub', resume)
            command = shlex.join(args) + '; rc=$?; printf "\nSession ended (code %s). Press Enter to close." "$rc"; read -r ignored'
            env = environment()
            env['ANI_WIDGET_DOWNLOAD_FIRST'] = '1' if self.download_first.get() else '0'
            subprocess.Popen([BASH, '-c', command], env=env, cwd=BASE, creationflags=subprocess.CREATE_NEW_CONSOLE)
            self.status.set('Select a show / episode in the terminal. Controls work once video starts.')
        except (OSError, ValueError) as exc:
            messagebox.showerror(TITLE, str(exc))

    def control(self, command):
        try:
            send(command)
            self.status.set('Player: ' + str(command[0]))
        except OSError:
            self.status.set('No active player. Start an episode first.')

    def open_downloads(self):
        folder = BASE / 'cache'
        folder.mkdir(exist_ok=True)
        os.startfile(folder)

    def fix_sync(self):
        self.auto_intro.set(False)
        self.status.set('Resyncing playback…')
        def repair():
            try:
                position = send(['get_property', 'time-pos'])
                for prop, value in [('speed', 1), ('audio-delay', 0), ('sub-delay', 0),
                                    ('hwdec', 'auto'), ('video-sync', 'audio'),
                                    ('cache', 'yes'), ('cache-pause', True)]:
                    send(['set_property', prop, value])
                if position is not None:
                    send(['seek', position, 'absolute+exact'])
                self.sync_result = 'Resynced at 1×. Auto intro skipping is off.'
            except OSError:
                self.sync_result = 'Could not resync. Try restarting the episode at 720p.'
        threading.Thread(target=repair, daemon=True).start()

    def speed(self, delta=0, reset=False):
        try:
            current = float(send(['get_property', 'speed']))
            value = 1.0 if reset else max(0.25, min(4.0, round(current + delta, 2)))
            send(['set_property', 'speed', value])
            self.status.set(f'Playback speed: {value:g}×')
        except (OSError, TypeError, ValueError):
            self.status.set('No active player. Start an episode first.')

    def adjust_audio(self, delta=0, reset=False):
        try:
            current = float(send(['get_property', 'audio-delay']))
            value = 0.0 if reset else round(current + delta, 2)
            send(['set_property', 'audio-delay', value])
            self.status.set(f'Audio offset: {value:+.1f}s (negative = earlier, positive = later)')
        except (OSError, TypeError, ValueError):
            self.status.set('No active player. Start an episode first.')

def main():
    if '--close-player' in sys.argv:
        close_player()
        return
    if '--playback-flags' in sys.argv:
        print(' '.join(playback_flags()))
        return
    user32 = ctypes.windll.user32
    user32.FindWindowW.restype = ctypes.c_void_p
    existing = user32.FindWindowW(None, TITLE)
    if existing:
        user32.ShowWindow(ctypes.c_void_p(existing), 9)
        user32.SetForegroundWindow(ctypes.c_void_p(existing))
        return
    root = tk.Tk()
    Widget(root)
    if '--smoke-test' in sys.argv:
        root.update()
        assert root.winfo_height() >= 510
        root.after(300, root.destroy)
    root.mainloop()

if __name__ == '__main__':
    main()
