import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import cache_episode
import rs_bridge
import widget


class CoreTests(unittest.TestCase):
    def test_episode_query_is_one_argument(self):
        title = "A title'; echo unintended"
        args = widget.cli_args(title, '2-3', '720', True)
        self.assertIn(title, args)
        self.assertEqual(args[-2:], ['-e', '2-3'])
        with self.assertRaises(ValueError):
            widget.cli_args(title, '2; exit', 'best', False)

    def test_next_uses_available_episode_list(self):
        self.assertEqual(rs_bridge.next_available(['1', '2', '3.5', '5'], '2'), '3.5')
        with self.assertRaises(ValueError):
            rs_bridge.next_available(['1', '2'], '2')

    def test_subtitle_gap_at_nonzero_intro_start(self):
        text = '00:00:00.000 --> 00:01:10.000\nScene\n00:02:40.000 --> 00:02:45.000\nScene'
        self.assertEqual(widget.subtitle_gaps(text), [(70, 160)])

    def test_overlapping_subtitles_do_not_create_false_gap(self):
        text = '00:00:00.000 --> 00:03:00.000\nLong cue\n00:00:05.000 --> 00:00:10.000\nShort cue\n00:01:40.000 --> 00:01:45.000\nAnother cue'
        self.assertEqual(widget.subtitle_gaps(text), [])

    def test_auto_intro_leaves_title_card_and_never_seeks_back(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(widget, 'BASE', Path(temp)), \
                patch.object(widget, 'send') as send:
            title = 'Show Episode 1'
            (Path(temp) / 'playing.txt.subtitle-title').write_text(title)
            (Path(temp) / 'playing.txt.vtt').write_text(
                '00:00:00.000 --> 00:01:10.000\nScene\n00:02:40.000 --> 00:02:45.000\nTitle')
            app = widget.Widget.__new__(widget.Widget)
            app.player_title = title
            app.subtitle_cache = (None, [])
            app.intro_info = Mock()
            app.status = Mock()
            app.auto_intro = Mock(get=Mock(return_value=True))
            app.skipped_intros = set()
            app.pending_position = 73
            app.pending_delay = 2
            app.check_intro()
            send.assert_called_once_with(['seek', 157, 'absolute+exact'])
            app.check_intro()
            send.assert_called_once()
            app.skipped_intros.clear()
            app.pending_position = 158
            app.check_intro()
            send.assert_called_once()

    def test_streaming_is_environment_default(self):
        env = widget.environment()
        self.assertEqual(env['ANI_WIDGET_DOWNLOAD_FIRST'], '0')
        self.assertIn('--cache-secs=30', env['ANI_CLI_PLAYER_FLAGS'])
        self.assertIn('respect_retry_after=1', env['ANI_CLI_PLAYER_FLAGS'])

    def test_handoff_keeps_live_values_even_if_shutdown_resets_saved_speed(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(widget, 'BASE', Path(temp)):
            path = Path(temp) / 'playback-settings.json'
            path.write_text('{"speed":1,"volume":100}')

            def ipc(command):
                if command == ['get_property', 'speed']:
                    return 2.25
                if command == ['get_property', 'volume']:
                    return 0
                if command == ['quit']:
                    path.write_text('{"speed":1,"volume":100}')
                else:
                    raise OSError('Player closed')

            with patch.object(widget, 'send', side_effect=ipc):
                widget.close_player()
            self.assertEqual(widget.playback_flags(), ['--speed=2.25', '--volume=0'])

    def test_playback_flags_reject_invalid_saved_settings(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(widget, 'BASE', Path(temp)):
            path = Path(temp) / 'playback-settings.json'
            for content in ['{broken', '[]', '{"speed":"1;quit","volume":true}',
                            '{"speed":NaN,"volume":-1}']:
                path.write_text(content)
                self.assertEqual(widget.playback_flags(), [])

    def test_retention_protects_active_and_recent_files(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            now = time.time()
            folders = []
            for digit, age in [('0', 90000), ('1', 3600), ('2', 90000)]:
                folder = root / (digit * 24)
                folder.mkdir()
                final = folder / 'episode.mkv'
                final.write_bytes(b'test')
                os.utime(final, (now - age, now - age))
                folders.append(folder)
            unrelated = root / 'personal'
            unrelated.mkdir()
            with patch.object(widget, 'send', return_value=str(folders[2] / 'episode.mkv')):
                self.assertEqual(cache_episode.cleanup_cache(root, now), 1)
            self.assertFalse(folders[0].exists())
            self.assertTrue(folders[1].exists())
            self.assertTrue(folders[2].exists())
            self.assertTrue(unrelated.exists())

    def test_backup_next_and_reload_keep_session_identity(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            session = dict(provider='anikoto2', id='anikoto2:test', title='Test', episode='6', mode='sub', quality='720')
            (root / 'rs-playing.json').write_text(json.dumps(session))
            options = argparse.Namespace(provider='anikoto2', resume=False, action='next', title='Test',
                                         episode='6', mode='sub', quality='best', query='', start=0)
            with patch.object(rs_bridge, 'BASE', root), patch.object(rs_bridge, 'query_json', return_value=['1', '6', '7']), \
                    patch.object(rs_bridge.subprocess, 'run', return_value=argparse.Namespace(returncode=0)) as launch:
                rs_bridge.run(options)
                saved = json.loads(launch.call_args.kwargs['env']['ANI_WIDGET_RS_SESSION'])
                self.assertEqual(saved['id'], 'anikoto2:test')
                self.assertEqual(saved['episode'], '7')
                options.action, options.start = 'reload', 52
                rs_bridge.run(options)
                saved = json.loads(launch.call_args.kwargs['env']['ANI_WIDGET_RS_SESSION'])
                self.assertEqual(saved['episode'], '6')
                self.assertEqual(launch.call_args.kwargs['env']['ANI_WIDGET_RS_START'], '52')


if __name__ == '__main__':
    unittest.main()
