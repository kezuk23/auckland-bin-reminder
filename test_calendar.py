import unittest
from datetime import date
from bin_calendar import reminder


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
