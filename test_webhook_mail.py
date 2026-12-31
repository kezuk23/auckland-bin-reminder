import json
import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from webhook_mail import main


class WebhookClientTests(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(temp) / 'mail.json'
        self.enterContext(patch.dict(os.environ, {
            'CALENDAR_MAIL_PATH': str(self.path),
            'GOOGLE_BRIDGE': 'https://script.google.com/macros/s/fake/exec#' + 'x' * 32,
        }))
        self.clock = self.enterContext(patch('webhook_mail.datetime', wraps=datetime))
        self.mock_send = self.enterContext(patch('webhook_mail.urlopen'))
        self.response = self.mock_send.return_value.__enter__.return_value

    def payload(self, key='2026-12-25'):
        self.path.write_text(json.dumps(dict(key=key, subject='Bin collection',
                                             body='Bins', created='2026-12-24T06:00:00Z')))

    def test_duplicate_acknowledgement_is_success(self):
        self.clock.now.return_value = datetime.fromisoformat('2026-12-25T02:38:00+13:00')
        self.payload()
        self.response.read.return_value = json.dumps(dict(accepted=True, key='2026-12-25', duplicate=True))
        main()
        self.mock_send.assert_called_once()
        request = self.mock_send.call_args.args[0]
        self.assertEqual(json.loads(request.data)['mail']['key'], '2026-12-25')

    def test_expired_or_wrong_week_payload_never_calls_webhook(self):
        self.payload()
        for at in ['2026-12-26T07:00:00+13:00', '2026-12-31T19:00:00+13:00']:
            self.clock.now.return_value = datetime.fromisoformat(at)
            main()
        self.mock_send.assert_not_called()

    def test_pending_response_is_not_retried(self):
        self.clock.now.return_value = datetime.fromisoformat('2026-12-25T02:38:00+13:00')
        self.payload()
        self.response.read.return_value = json.dumps(dict(error='Previous delivery unconfirmed'))
        with self.assertRaisesRegex(SystemExit, 'did not acknowledge'):
            main()
        self.mock_send.assert_called_once()
