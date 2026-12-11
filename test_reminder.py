import unittest
from datetime import date
from unittest.mock import patch, MagicMock
from reminder import parse_dates, deliver, weekly_message


def page(rubbish='Friday, 11 December', food='Friday, 11 December', recycling='Friday, 11 December'):
    return f'<div class="acpl-schedule-card"><h4>Household collection</h4>Rubbish: <b>{rubbish}</b> Food scraps: <b>{food}</b> Recycling: <b>{recycling}</b></div><div class="acpl-schedule-card"><h4>Commercial collection</h4>Rubbish: Saturday, 12 December</div>'


class DateTests(unittest.TestCase):
    def test_household_not_commercial(self):
        dates = parse_dates(page(), date(2026, 12, 6))
        self.assertEqual(set(dates.values()), {date(2026, 12, 11)})

    def test_year_rollover(self):
        dates = parse_dates(page('Saturday, 2 January', 'Saturday, 2 January', 'Saturday, 9 January'), date(2026, 12, 31))
        self.assertEqual(dates['Rubbish'], date(2027, 1, 2))
        self.assertEqual(dates['Recycling'], date(2027, 1, 9))

    def test_holiday_shift_and_recycling_separate(self):
        dates = parse_dates(page('Saturday, 26 December', 'Saturday, 26 December', 'Saturday, 2 January'), date(2026, 12, 25))
        due = [k for k, v in dates.items() if v == date(2026, 12, 26)]
        self.assertEqual(due, ['Rubbish', 'Food scraps'])

    def test_thursday_email_uses_confirmed_bins_and_evening(self):
        today = date(2026, 12, 24)
        for day, evening in [('Friday, 25 December', 'Thursday night'), ('Saturday, 26 December', 'Friday night')]:
            dates = parse_dates(page(day, day, 'Friday, 1 January'), today)
            subject, body = weekly_message(dates, today, 'source')
            self.assertIn(day.split(',')[0], subject)
            self.assertIn(evening, body)
            self.assertIn('Rubbish, Food scraps', body)
            self.assertNotIn('Recycling', body)

    def test_reject_stale_page(self):
        with self.assertRaises(ValueError):
            parse_dates(page(), date(2026, 12, 12))

    def test_reject_changed_layout(self):
        with self.assertRaises(ValueError):
            parse_dates('<h1>406 Not Acceptable</h1>', date(2026, 12, 6))

    def test_reject_weekday_mismatch(self):
        with self.assertRaises(ValueError):
            parse_dates(page('Monday, 11 December'), date(2026, 12, 6))


class DeliveryTests(unittest.TestCase):
    @patch('reminder.State')
    @patch('reminder.smtplib.SMTP')
    def test_sent_date_does_not_send_again(self, smtp, state):
        state.return_value.data = {'2026-12-11': 'sent'}
        deliver('subject', 'body', '2026-12-11')
        smtp.assert_not_called()

    @patch('reminder.State')
    @patch('reminder.smtplib.SMTP')
    def test_ambiguous_send_stops_retry(self, smtp, state):
        state.return_value.data = {'2026-12-11': 'pending'}
        with self.assertRaises(RuntimeError):
            deliver('subject', 'body', '2026-12-11')
        smtp.assert_not_called()

    @patch.dict('os.environ', {'GMAIL_USERNAME': 'test@example.com', 'GMAIL_APP_PASSWORD': 'test'})
    @patch('reminder.State')
    @patch('reminder.smtplib.SMTP')
    def test_pending_record_precedes_send_and_sent_record_follows(self, smtp, state):
        state.return_value.data = {}
        order = MagicMock()
        order.attach_mock(state.return_value.save, 'save')
        client = smtp.return_value.__enter__.return_value
        client.send_message.return_value = {}
        order.attach_mock(client.send_message, 'send')
        deliver('subject', 'body', '2026-12-11')
        self.assertEqual([c[0] for c in order.mock_calls], ['save', 'send', 'save'])
        self.assertEqual(state.return_value.save.call_args_list[0].args, ('2026-12-11', 'pending'))
        self.assertEqual(state.return_value.save.call_args_list[1].args, ('2026-12-11', 'sent'))


if __name__ == '__main__':
    unittest.main()
