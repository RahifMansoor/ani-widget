import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest
import uuid
import wave
from unittest.mock import Mock, patch

import widget
import watch_history


class HistoryReaderTests(unittest.TestCase):
    def test_next_uses_last_episode_after_player_closes(self):
        for provider in ['Miruro', 'Anikoto2']:
            with self.subTest(provider=provider), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                entry = dict(title='Example', episode='6', id='provider-id', provider=provider,
                             mode='sub', quality='best', position=90, updated_at=100)
                (root / 'watch-history.json').write_text(json.dumps({'entries': {'x': entry}}))
                view = widget.Widget.__new__(widget.Widget)
                view.provider = Mock(get=Mock(return_value=provider))
                view.download_first = Mock(get=Mock(return_value=False))
                view.audio = Mock(get=Mock(return_value='Sub'))
                view.quality = Mock(get=Mock(return_value='best'))
                view.auto_next_attempted = set()
                view.status = Mock()
                with patch.object(widget, 'BASE', root), patch.object(widget, 'send', side_effect=FileNotFoundError()), \
                        patch.object(widget.subprocess, 'Popen') as launch:
                    self.assertTrue(view.start_next_episode())
                    if provider == 'Miruro':
                        self.assertEqual(launch.call_args.kwargs['env']['ANI_WIDGET_EPISODE'], '6')
                        self.assertEqual(launch.call_args.kwargs['env']['ANI_WIDGET_ID'], 'provider-id')
                    else:
                        self.assertIn('--show-id', launch.call_args.args[0])
                    launch.reset_mock()
                    self.assertFalse(view.start_next_episode(expected_title='Example Episode 6'))
                    launch.assert_not_called()

    def test_backup_read_percent_and_time(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'watch-history.json').write_text('{interrupted write')
            (root / 'watch-history.json.bak').write_text(json.dumps({'entries': {
                'episode': {'title': 'Example', 'episode': '6', 'position': 90, 'duration': 120,
                            'watched_seconds': 30, 'updated_at': 100}
            }}))
            entry = watch_history.load_entries(root)[0]
            self.assertEqual(entry['position'], 90)
            self.assertEqual(watch_history.viewed_percent(entry), 25)
            self.assertEqual(watch_history.timestamp(3661), '1:01:01')

    def test_resume_keeps_provider_id_and_timestamp(self):
        view = widget.Widget.__new__(widget.Widget)
        view.navigation_pending = False
        view.status = type('Value', (), {'set': lambda self, value: None})()
        view.provider = view.status
        entry = dict(title='Example', episode='6', id='anikoto2:opaque-id', provider='anikoto2',
                     mode='sub', quality='720', position=123)
        with tempfile.TemporaryDirectory() as temp, patch.object(widget, 'BASE', Path(temp)), \
                patch.object(widget.subprocess, 'Popen') as launch:
            view.resume_history(entry)
            args = launch.call_args.args[0]
            self.assertEqual(args[args.index('--show-id') + 1], 'anikoto2:opaque-id')
            self.assertEqual(float(args[args.index('--start') + 1]), 121)
            self.assertTrue(view.navigation_pending)


@unittest.skipUnless(os.name == 'nt' and Path(widget.MPV).is_file(), 'Requires Windows mpv')
class PlayerHistoryTests(unittest.TestCase):
    def wait_for(self, predicate):
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            try:
                if predicate():
                    return
            except (OSError, ValueError, IndexError):
                pass
            time.sleep(.1)
        self.fail('Timed out waiting for player progress')

    def test_player_records_progress_excludes_seek_and_resumes(self):
        with tempfile.TemporaryDirectory(prefix='ani history ') as temp:
            root = Path(temp)
            script = root / 'watch-history.lua'
            shutil.copyfile(widget.BASE / script.name, script)
            (root / 'playing.txt').write_text('al:1\nHistory Test\n6\nsub\nbest\n')
            media = root / 'media.wav'
            with wave.open(str(media), 'wb') as audio:
                audio.setnchannels(1); audio.setsampwidth(1); audio.setframerate(8000)
                audio.writeframes(b'\x80' * 8000 * 120)
            pipe = r'\\.\pipe\ani-history-test-' + uuid.uuid4().hex
            env = os.environ.copy(); env['ANI_WIDGET_PROVIDER'] = 'Miruro'
            with patch.object(widget, 'PIPE', pipe):
                def start(position=0):
                    return subprocess.Popen([widget.MPV, '--no-config', '--no-terminal', '--ao=null', '--vo=null',
                        '--input-ipc-server=' + pipe, '--script=' + str(script),
                        '--force-media-title=History Test Episode 6', '--start=' + str(position), str(media)],
                        env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                def stop(process):
                    try:
                        widget.send(['quit']); process.wait(timeout=5)
                    finally:
                        if process.poll() is None:
                            process.kill(); process.wait(timeout=5)
                process = start()
                try:
                    self.wait_for(lambda: (widget.send(['get_property', 'time-pos']) or 0) >= 2.2)
                    widget.send(['set_property', 'pause', True])
                    self.wait_for(lambda: bool(watch_history.load_entries(root)))
                    before = watch_history.load_entries(root)[0]
                    self.assertGreater(before['watched_seconds'], 0)
                    widget.send(['seek', 60, 'absolute+exact'])
                    widget.send(['set_property', 'pause', False])
                    self.wait_for(lambda: (widget.send(['get_property', 'time-pos']) or 0) >= 62)
                    widget.send(['set_property', 'pause', True])
                finally:
                    stop(process)
                saved = watch_history.load_entries(root)[0]
                self.assertGreaterEqual(saved['position'], 60)
                self.assertLess(saved['watched_seconds'], 10)
                self.assertEqual(saved['id'], 'al:1')
                process = start(saved['position'])
                try:
                    self.wait_for(lambda: (widget.send(['get_property', 'time-pos']) or 0) >= saved['position'])
                    self.assertLess(widget.send(['get_property', 'time-pos']) - saved['position'], 3)
                finally:
                    stop(process)
                self.assertGreaterEqual(watch_history.load_entries(root)[0]['watched_seconds'], saved['watched_seconds'])
