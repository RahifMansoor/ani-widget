import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import widget


class AutoNextTests(unittest.TestCase):
    def setUp(self):
        self.app = widget.Widget.__new__(widget.Widget)
        self.app.status = Mock()
        self.app.auto_next = Mock(get=Mock(return_value=True))
        self.app.auto_next_attempted = set()
        self.app.navigation_pending = False
        self.app.navigation_from = None
        self.app.navigation_reload = False
        self.app.pending_auto_next = ('Show Episode 1', 1340, 1400, False)
        self.app.provider = Mock(get=Mock(return_value='Anikoto'))
        self.app.download_first = Mock(get=Mock(return_value=False))
        self.app.audio = Mock(get=Mock(return_value='Sub'))
        self.app.quality = Mock(get=Mock(return_value='best'))

    def test_threshold_pause_unknown_duration_and_disabled(self):
        for sample in [
            ('Show Episode 1', 1339, 1400, False),
            ('Show Episode 1', 1340, 1400, True),
            ('Show Episode 1', 1340, None, False),
            ('Show Episode 1', 1400, 1400, False),
            ('Show Episode 1', 5, 30, False),
            ('Other video', 1340, 1400, False),
        ]:
            with self.subTest(sample=sample), patch.object(self.app, 'next_episode') as launch:
                self.app.pending_auto_next = sample
                self.app.check_auto_next()
                launch.assert_not_called()
        self.app.pending_auto_next = ('Show Episode 1', 1340, 1400, False)
        self.app.auto_next.get.return_value = False
        with patch.object(self.app, 'next_episode') as launch:
            self.app.check_auto_next()
            launch.assert_not_called()
        self.app.auto_next.get.return_value = True
        with patch.object(self.app, 'next_episode') as launch:
            self.app.check_auto_next()
            self.app.check_auto_next()
            launch.assert_called_once_with(expected_title='Show Episode 1')

    def test_manual_and_auto_share_reservation_in_both_orders_and_providers(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(widget, 'BASE', Path(temp)):
            (Path(temp) / 'playing.txt').write_text('id\nShow\n1\nsub\nbest\n')
            for provider in ['Miruro', 'Anikoto', 'Anikoto2']:
                for auto_first in [True, False]:
                    with self.subTest(provider=provider, auto_first=auto_first):
                        self.app.provider.get.return_value = provider
                        self.app.navigation_pending = False
                        self.app.auto_next_attempted.clear()
                        self.app.pending_auto_next = ('Show Episode 1', 1340, 1400, False)
                        with patch.object(widget, 'send', return_value='Show Episode 1'), \
                                patch.object(widget.subprocess, 'Popen') as launch:
                            # A reentrant click during process creation is also blocked.
                            launch.side_effect = lambda *a, **k: (self.app.next_episode(), Mock())[1]
                            if auto_first:
                                self.app.check_auto_next()
                                self.app.next_episode()
                            else:
                                self.app.next_episode()
                                self.app.check_auto_next()
                            launch.assert_called_once()
                            # READY alone cannot unlock navigation while the old player remains.
                            self.app.stream_loading = False
                            self.app.confirm_navigation()
                            self.app.next_episode()
                            self.assertTrue(self.app.navigation_pending)
                            launch.assert_called_once()
                            self.app.pending_auto_next = ('Show Episode 2', 5, 1400, False)
                            self.app.confirm_navigation()
                            self.assertFalse(self.app.navigation_pending)
                            self.app.next_episode()
                            self.assertEqual(launch.call_count, 2)

    def test_stale_sample_cannot_skip_new_episode(self):
        with patch.object(widget, 'send', return_value='Show Episode 2'), \
                patch.object(widget.subprocess, 'Popen') as launch:
            self.app.check_auto_next()
            launch.assert_not_called()
            self.assertFalse(self.app.navigation_pending)

    def test_failed_auto_attempt_does_not_loop_but_manual_retry_is_allowed(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(widget, 'BASE', Path(temp)), \
                patch.object(widget, 'send', return_value='Show Episode 1'), \
                patch.object(widget.subprocess, 'Popen', side_effect=OSError('failed')) as launch:
            self.app.check_auto_next()
            self.assertFalse(self.app.navigation_pending)
            self.app.check_auto_next()
            launch.assert_called_once()
            self.app.next_episode()
            self.assertEqual(launch.call_count, 2)

    def test_preference_is_saved(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(widget, 'BASE', Path(temp)):
            self.app.save_preferences()
            self.assertEqual(json.loads((Path(temp) / 'widget-preferences.json').read_text()), {'auto_next': True})
