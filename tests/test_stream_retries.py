import functools
import http.server
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import time
import unittest

import widget


@unittest.skipUnless(os.name == 'nt' and Path(widget.MPV).is_file() and shutil.which('ffmpeg'), 'Requires Windows mpv and FFmpeg')
class StreamRetryTests(unittest.TestCase):
    def test_hls_retry_after_preserves_rejected_segment(self):
        with tempfile.TemporaryDirectory(prefix='ani hls ') as temp:
            root = Path(temp)
            subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'lavfi', '-i', 'color=c=blue:s=160x90:r=10',
                '-t', '6', '-c:v', 'libx264', '-g', '10', '-hls_time', '1', '-hls_list_size', '0',
                '-hls_segment_filename', str(root / 'segment%03d.jpg'), str(root / 'index.m3u8')], check=True)
            class Handler(http.server.SimpleHTTPRequestHandler):
                attempts = []
                manifests = 0
                def log_message(self, *args):
                    pass
                def do_GET(self):
                    if self.path == '/index.m3u8':
                        # Some real hosts end a complete playlist with an
                        # inaccurate length. This must not cause an EOF retry loop.
                        Handler.manifests += 1
                        body = (root / 'index.m3u8').read_bytes()
                        self.send_response(200)
                        self.send_header('Content-Type', 'application/vnd.apple.mpegurl')
                        self.send_header('Content-Length', str(len(body) + 1))
                        self.send_header('Connection', 'close')
                        self.end_headers()
                        self.wfile.write(body)
                        self.close_connection = True
                        return
                    if self.path.endswith('segment002.jpg'):
                        Handler.attempts.append(time.monotonic())
                        if len(Handler.attempts) <= 3:
                            self.send_response(429)
                            self.send_header('Retry-After', '1')
                            self.send_header('Content-Length', '0')
                            self.end_headers()
                            return
                    super().do_GET()
            server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Handler, directory=str(root)))
            threading.Thread(target=server.serve_forever, daemon=True).start()
            flags = [arg for arg in widget.environment()['ANI_CLI_PLAYER_FLAGS'].split() if not arg.startswith('--input-ipc-server=')]
            log = root / 'mpv.log'
            try:
                result = subprocess.run([widget.MPV, '--no-config', '--idle=no', '--vo=null', '--ao=null', '--speed=4',
                    '--log-file=' + str(log), *flags, f'http://127.0.0.1:{server.server_port}/index.m3u8'],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=25)
                self.assertEqual(result.returncode, 0)
                self.assertGreaterEqual(len(Handler.attempts), 4)
                self.assertGreaterEqual(Handler.attempts[-1] - Handler.attempts[0], 2.5)
                self.assertLessEqual(Handler.manifests, 3)
                self.assertNotIn('failed too many times, skipping', log.read_text(errors='replace'))
            finally:
                server.shutdown()
                server.server_close()
