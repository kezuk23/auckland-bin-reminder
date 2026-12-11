"""Build a household bin reminder from Auckland dates, without a live lookup."""
import argparse
import json
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

RECYCLING_FRIDAY = date(2026, 12, 11)
# Auckland-specific holiday table, checked 11 December 2026.
# https://www.deets.co.nz/bin-day/auckland (links to Council's published table)
MOVED = {
    date(2026, 12, 25): date(2026, 12, 26),
    date(2027, 1, 1): date(2027, 1, 2),
    date(2027, 1, 8): date(2027, 1, 9),
}


def reminder(friday, preview):
    if friday.weekday() != 4:
        raise ValueError('Expected a nominal Friday collection')
    actual = MOVED.get(friday, friday)
    bins = ['Rubbish', 'Food scraps']
    if (friday - RECYCLING_FRIDAY).days % 14 == 0:
        bins.append('Recycling')
    day = actual.strftime('%A %d %B %Y')
    evening = actual - timedelta(days=1)
    subject = ('[Test] ' if preview else '') + f'Bin collection: {day}'
    lines = [f'Put these bins out on {evening:%A %d %B} evening:', *['• ' + b for b in bins]]
    if actual != friday:
        lines.extend(['', f'Holiday change: collection moves from {friday:%A %d %B} to {day}.'])
    lines += ['', 'Have the bins at the kerb before 7 am on collection day.']
    if preview:
        lines.insert(0, 'This is a calendar preview.\n')
    return subject, '\n'.join(lines)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['check', 'test-reminder', 'send'])
    parser.add_argument('--preview-friday', default='')
    args = parser.parse_args()
    now = datetime.now(ZoneInfo('Pacific/Auckland'))
    friday = now.date() + timedelta(days=(4 - now.weekday()) % 7)
    if args.preview_friday and args.mode != 'send':
        friday = date.fromisoformat(args.preview_friday)
    if args.mode == 'send' and (now.weekday() != 3 or now.hour < 19):
        raise SystemExit('Weekly delivery requires Thursday evening in Auckland')
    preview = args.mode != 'send'
    subject, body = reminder(friday, preview)
    print(subject, body, sep='\n\n')
    if args.mode != 'check':
        path = Path('.state/calendar-mail.json')
        path.parent.mkdir(exist_ok=True)
        import os
        key = 'test-' + os.environ['GITHUB_RUN_ID'] if preview else friday.isoformat()
        if not path.exists() or json.loads(path.read_text())['key'] != key:
            path.write_text(json.dumps(dict(key=key, subject=subject, body=body,
                                            created=now.isoformat()), ensure_ascii=False, indent=2) + '\n')
