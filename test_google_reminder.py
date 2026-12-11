import os
import sys
import unittest
from unittest.mock import patch

from reminder import main
from test_reminder import page


class GoogleReminderTests(unittest.TestCase):
    @patch.dict(os.environ, {'GOOGLE_BRIDGE': 'configured', 'COUNCIL_URL':
        'https://www.aucklandcouncil.govt.nz/en/rubbish-recycling/rubbish-recycling-collections/rubbish-recycling-collection-days/00000000000.html'})
    @patch.object(sys, 'argv', ['reminder.py', '--mode', 'test-reminder'])
    @patch('reminder.State')
    @patch('reminder.google_service')
    def test_preview_reads_live_source_before_mail(self, service, state):
        from datetime import datetime
        state.return_value.data = {}
        with patch('reminder.datetime', wraps=datetime) as clock:
            clock.now.return_value = datetime(2026, 12, 24, 19)
            service.side_effect = [{'html': page('Saturday, 26 December', 'Saturday, 26 December',
                                                 'Friday, 1 January')}, {'accepted': True}]
            main()
            self.assertEqual([call.args[0] for call in service.call_args_list], ['lookup', 'send'])
            message = service.call_args.kwargs
            self.assertIn('Saturday', message['subject'])
            self.assertIn('Friday night', message['body'])
            self.assertNotIn('Recycling', message['body'])
            state.return_value.save.assert_called_with('preview-2026-12-24', 'sent')
            service.reset_mock()
            service.side_effect = RuntimeError('Council returned HTTP 406')
            with self.assertRaisesRegex(RuntimeError, '406'):
                main()
            self.assertEqual(service.call_count, 1)
