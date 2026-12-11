import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import widget


@unittest.skipUnless(os.name == 'nt' and Path(widget.MPV).is_file(), 'Requires Windows mpv')
class DiagnosticsTests(unittest.TestCase):
    def test_logs_distinguish_eof_and_failed_media(self):
        with tempfile.TemporaryDirectory(prefix='ani diagnostics ') as temp:
            root = Path(temp)
            (root / 'logs').mkdir()
            script = root / 'player-diagnostics.lua'
            shutil.copyfile(widget.BASE / script.name, script)
            for media, reason in [('av://lavfi:color=c=black:s=16x16:r=1:d=1', 'eof'),
                                  (str(root / 'missing-video.mkv'), 'error')]:
                subprocess.run([widget.MPV, '--no-config', '--vo=null', '--ao=null', '--no-terminal',
                                '--script=' + str(script), media], stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, timeout=10)
                entries = [json.loads(line) for line in (root / 'logs/player-events.jsonl').read_text().splitlines()]
                ended = [entry for entry in entries if entry['event'] == 'end-file'][-1]
                self.assertEqual(ended['reason'], reason)
                self.assertTrue(Path(ended['log_file']).is_file())
                self.assertNotIn('url', ended)
