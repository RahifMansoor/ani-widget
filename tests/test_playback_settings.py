"""Exercise the Lua script in real mpv processes without media or network access."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest
import uuid
from unittest.mock import patch

import widget


@unittest.skipUnless(os.name == 'nt' and Path(widget.MPV).is_file(), 'Requires Windows mpv')
class PlaybackSettingsTests(unittest.TestCase):
    def wait_for(self, read, expected):
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            try:
                if read() == expected:
                    return
            except (OSError, ValueError):
                pass
            time.sleep(0.05)
        self.fail(f'Timed out waiting for {expected!r}')

    def test_settings_survive_player_exit_and_corrupt_file(self):
        with tempfile.TemporaryDirectory(prefix='ani settings ') as temp:
            script = Path(temp) / 'playback-settings.lua'
            shutil.copyfile(widget.BASE / script.name, script)
            settings = script.with_suffix('.json')
            pipe = r'\\.\pipe\ani-settings-test-' + uuid.uuid4().hex
            with patch.object(widget, 'PIPE', pipe):
                def run_player(check):
                    with patch.object(widget, 'BASE', Path(temp)):
                        flags = widget.playback_flags()
                    process = subprocess.Popen([
                        widget.MPV, '--no-config', '--idle=yes', '--vo=null', '--ao=null',
                        '--no-terminal', '--input-ipc-server=' + pipe, '--script=' + str(script),
                        '--reset-on-next-file=speed,volume', *flags,
                        'av://lavfi:color=c=black:s=16x16:r=1:d=120',
                    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    try:
                        self.wait_for(lambda: widget.send(['get_property', 'idle-active']), False)
                        self.wait_for(lambda: widget.send(['get_property', 'time-pos']) is not None, True)
                        check()
                    finally:
                        try:
                            try:
                                widget.send(['quit'])
                            except OSError:
                                pass
                            process.wait(timeout=5)
                        finally:
                            if process.poll() is None:
                                process.kill()
                                process.wait(timeout=5)

                def change():
                    widget.send(['set_property', 'speed', 1.75])
                    widget.send(['set_property', 'volume', 35])
                    self.wait_for(lambda: json.loads(settings.read_text()), {'speed': 1.75, 'volume': 35})
                    with patch.object(widget, 'BASE', Path(temp)):
                        widget.close_player()
                        self.assertEqual(widget.playback_flags(), ['--speed=1.75', '--volume=35'])

                def restored():
                    self.wait_for(lambda: widget.send(['get_property', 'speed']), 1.75)
                    self.assertEqual(widget.send(['get_property', 'volume']), 35)
                    # A silent volume and an explicit speed reset must also persist.
                    widget.send(['set_property', 'volume', 0])
                    widget.send(['set_property', 'speed', 1])
                    self.wait_for(lambda: json.loads(settings.read_text()), {'speed': 1, 'volume': 0})

                run_player(change)
                run_player(restored)
                run_player(lambda: self.assertEqual(widget.send(['get_property', 'volume']), 0))
                settings.write_text('{broken')
                run_player(change)
