import contextlib
import io
import json
import os
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch

from bin_calendar import AUCKLAND, delivery_friday, main, prepare_mail, reminder


def instant(value):
    return datetime.fromisoformat(value)


class CalendarTests(unittest.TestCase):
    def test_calendar(self):
        for nominal, actual, recycling in [
            ('2026-12-18', 'Friday 18 December', False),
            ('2026-12-25', 'Saturday 26 December', True),
            ('2027-01-01', 'Saturday 02 January', False),
            ('2027-01-08', 'Saturday 09 January', True),
            ('2027-01-15', 'Friday 15 January', False),
        ]:
            with self.subTest(friday=nominal):
                subject, body = reminder(date.fromisoformat(nominal), True)
                self.assertIn(actual, subject)
                self.assertEqual('Recycling' in body, recycling)
                self.assertIn('Rubbish', body)
                self.assertIn('Food scraps', body)


class SchedulingTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))

    def test_exact_failed_runs(self):
        for created, executed, key, day, recycling in [
            ('2026-12-17T12:47:02Z', '2026-12-17T12:47:19Z',
             '2026-12-18', 'Friday 18 December', False),
            ('2026-12-24T13:38:37Z', '2026-12-24T13:38:45Z',
             '2026-12-25', 'Saturday 26 December', True),
        ]:
            with self.subTest(key=key):
                mail = prepare_mail('send', instant(executed), run_created_at=instant(created))
                self.assertEqual(mail['key'], key)
                self.assertIn(day, mail['subject'])
                self.assertEqual('Recycling' in mail['body'], recycling)
                if recycling:
                    self.assertIn('Friday 25 December evening', mail['body'])
                else:
                    self.assertIn('Put these bins out now', mail['body'])

    def test_delivery_boundaries_and_dst(self):
        # Thursday 19:00 local = 06:00 UTC during NZDT, 07:00 UTC during NZST.
        cases = [
            ('2027-01-14T05:59:59Z', None),
            ('2027-01-14T06:00:00Z', '2027-01-15'),
            ('2027-01-14T17:59:59Z', '2027-01-15'),
            ('2027-01-14T18:00:00Z', None),
            ('2027-07-08T06:59:59Z', None),
            ('2027-07-08T07:00:00Z', '2027-07-09'),
            ('2027-07-08T18:59:59Z', '2027-07-09'),
            ('2027-07-08T19:00:00Z', None),
            # Thursdays immediately before and after NZ's April DST change.
            ('2027-04-01T06:00:00Z', '2027-04-02'),
            ('2027-04-08T06:00:00Z', None),
            ('2027-04-08T07:00:00Z', '2027-04-09'),
            # Thursdays immediately before and after September spring-forward.
            ('2027-09-23T07:00:00Z', '2027-09-24'),
            ('2027-09-30T06:00:00Z', '2027-10-01'),
            ('2027-01-16T12:00:00+13:00', None),
            ('2027-01-18T19:00:00+13:00', None),
        ]
        for at, expected in cases:
            with self.subTest(at=at):
                result = delivery_friday(instant(at))
                self.assertEqual(result.isoformat() if result else None, expected)

    def test_all_recorded_holiday_moves_and_cutoffs(self):
        for thursday, nominal, actual, recycling in [
            ('2026-12-24', '2026-12-25', '2026-12-26', True),
            ('2026-12-31', '2027-01-01', '2027-01-02', False),
            ('2027-01-07', '2027-01-08', '2027-01-09', True),
        ]:
            with self.subTest(nominal=nominal):
                origin = instant(thursday + 'T19:00:00+13:00')
                for timestamp in (thursday + 'T19:00:00+13:00',
                                  nominal + 'T19:00:00+13:00',
                                  actual + 'T06:59:59+13:00'):
                    mail = prepare_mail('send', instant(timestamp), run_created_at=origin)
                    self.assertEqual(mail['key'], nominal)
                    self.assertIn('Saturday', mail['subject'])
                    self.assertIn('Holiday change', mail['body'])
                    self.assertEqual('Recycling' in mail['body'], recycling)
                self.assertIn('Put these bins out now', mail['body'])
                self.assertIsNone(delivery_friday(instant(actual + 'T07:00:00+13:00'), origin))

    def test_stale_run_cannot_send_next_week(self):
        origin = instant('2026-12-24T13:38:37Z')
        now = instant('2026-12-31T19:00:00+13:00')
        self.assertIsNone(prepare_mail('send', now, run_created_at=origin))
        self.assertEqual(prepare_mail('send', now)['key'], '2027-01-01')

    def test_backup_attempts_and_reruns_share_one_key(self):
        attempts = ['2026-12-24T19:00:00+13:00', '2026-12-24T19:17:00+13:00',
                    '2026-12-25T02:17:00+13:00', '2026-12-25T02:38:00+13:00']
        mails = [prepare_mail('send', instant(at), run_created_at=instant(at),
                              run_id=str(i + 100)) for i, at in enumerate(attempts)]
        self.assertEqual({mail['key'] for mail in mails}, {'2026-12-25'})
        self.assertEqual(len({mail['created'] for mail in mails}), 4)

    def test_preview_does_not_change_live_key(self):
        now = instant('2026-12-24T19:00:00+13:00')
        self.assertIsNone(prepare_mail('check', now, '2027-01-08'))
        preview = prepare_mail('test-reminder', now, '2027-01-08', run_id='123')
        self.assertEqual(preview['key'], 'test-123')
        self.assertIn('Saturday 09 January', preview['subject'])
        live = prepare_mail('send', now, '2027-01-08', run_id='123')
        self.assertEqual(live['key'], '2026-12-25')

    def test_naive_timestamp_fails_closed(self):
        with self.assertRaisesRegex(ValueError, 'timezone-aware'):
            delivery_friday(datetime(2026, 12, 24, 19))

    def test_cli_check_and_expired_send_do_not_create_payload(self):
        with tempfile.TemporaryDirectory() as temp:
            mail_path = Path(temp) / 'mail.json'
            output = Path(temp) / 'output'
            env = {'CALENDAR_MAIL_PATH': str(mail_path), 'GITHUB_OUTPUT': str(output),
                   'GITHUB_ACTIONS': 'true'}
            with patch.dict(os.environ, env), patch('bin_calendar.datetime', wraps=datetime) as clock:
                clock.now.return_value = instant('2026-12-26T07:00:00+13:00')
                with patch('sys.argv', ['bin_calendar.py', 'check', '--preview-friday', '2027-01-08']):
                    main()
                with patch('sys.argv', ['bin_calendar.py', 'send', '--run-created-at',
                                       '2026-12-24T06:00:00Z']):
                    main()
                self.assertFalse(mail_path.exists())
                self.assertEqual(output.read_text().splitlines(), ['ready=false', 'ready=false'])

    def test_github_send_requires_original_creation_timestamp(self):
        with patch.dict(os.environ, {'GITHUB_ACTIONS': 'true'}), \
                patch('sys.argv', ['bin_calendar.py', 'send']), \
                contextlib.redirect_stderr(io.StringIO()) as err:
            with self.assertRaises(SystemExit) as raised:
                main()
        self.assertEqual(raised.exception.code, 2)
        self.assertIn('requires --run-created-at', err.getvalue())

    def test_cli_output_and_payload_refresh(self):
        with tempfile.TemporaryDirectory() as temp:
            mail_path = Path(temp) / 'mail.json'
            output = Path(temp) / 'output'
            env = {'CALENDAR_MAIL_PATH': str(mail_path), 'GITHUB_OUTPUT': str(output),
                   'GITHUB_ACTIONS': 'true', 'GITHUB_RUN_ID': '123'}
            argv = ['bin_calendar.py', 'send', '--run-created-at', '2026-12-24T06:00:00Z']
            with patch.dict(os.environ, env), patch('sys.argv', argv), \
                    patch('bin_calendar.datetime', wraps=datetime) as clock:
                for at in ['2026-12-24T19:00:00+13:00', '2026-12-25T02:38:00+13:00']:
                    clock.now.return_value = instant(at).astimezone(AUCKLAND)
                    main()
                    self.assertEqual(json.loads(mail_path.read_text())['created'], at)
                clock.now.return_value = instant('2026-12-26T07:00:00+13:00')
                main()
                self.assertEqual(output.read_text().splitlines(),
                                 ['ready=true', 'ready=true', 'ready=false'])
