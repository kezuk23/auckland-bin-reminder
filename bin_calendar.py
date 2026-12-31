"""Build a household bin reminder from Auckland dates, without a live lookup."""
import argparse
import json
import os
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

AUCKLAND = ZoneInfo('Pacific/Auckland')
RECYCLING_FRIDAY = date(2026, 12, 11)
# Auckland-specific holiday table, checked 11 December 2026.
# https://www.deets.co.nz/bin-day/auckland (links to Council's published table)
MOVED = {
    date(2026, 12, 25): date(2026, 12, 26),
    date(2027, 1, 1): date(2027, 1, 2),
    date(2027, 1, 8): date(2027, 1, 9),
}


def auckland_time(value):
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError('Expected a timezone-aware timestamp')
    return value.astimezone(AUCKLAND)


def delivery_friday(now, run_created_at=None):
    """Return the original run's nominal Friday only while delivery is useful."""
    now = auckland_time(now)
    origin = auckland_time(run_created_at) if run_created_at is not None else now
    thursday = origin.date() - timedelta(days=(origin.weekday() - 3) % 7)
    friday = thursday + timedelta(days=1)
    opens = datetime.combine(thursday, time(19), AUCKLAND)
    closes = datetime.combine(MOVED.get(friday, friday), time(7), AUCKLAND)
    if opens <= now < closes:
        return friday
    return None


def reminder(friday, preview, now=None):
    if friday.weekday() != 4:
        raise ValueError('Expected a nominal Friday collection')
    actual = MOVED.get(friday, friday)
    bins = ['Rubbish', 'Food scraps']
    if (friday - RECYCLING_FRIDAY).days % 14 == 0:
        bins.append('Recycling')
    day = actual.strftime('%A %d %B %Y')
    evening = actual - timedelta(days=1)
    subject = ('[Test] ' if preview else '') + f'Bin collection: {day}'
    instruction = f'Put these bins out on {evening:%A %d %B} evening:'
    if not preview and now is not None and auckland_time(now).date() == actual:
        instruction = 'Collection is today. Put these bins out now:'
    lines = [instruction, *['• ' + b for b in bins]]
    if actual != friday:
        lines.extend(['', f'Holiday change: collection moves from {friday:%A %d %B} to {day}.'])
    lines += ['', 'Have the bins at the kerb before 7 am on collection day.']
    if preview:
        lines.insert(0, 'This is a calendar preview.\n')
    return subject, '\n'.join(lines)


def prepare_mail(mode, now, preview_friday='', run_created_at=None, run_id=None):
    """Build a fresh payload, or return None for a check or expired send."""
    now = auckland_time(now)
    preview = mode != 'send'
    if preview:
        friday = (date.fromisoformat(preview_friday) if preview_friday else
                  now.date() + timedelta(days=(4 - now.weekday()) % 7))
    else:
        friday = delivery_friday(now, run_created_at)
        if friday is None:
            print('No reminder: outside the original collection delivery window in Auckland')
            return None
    subject, body = reminder(friday, preview, now)
    print(subject, body, sep='\n\n')
    if mode == 'check':
        return None
    if preview and (not run_id or not run_id.isascii() or not run_id.isdecimal()):
        raise ValueError('Preview delivery requires a numeric GITHUB_RUN_ID')
    key = 'test-' + run_id if preview else friday.isoformat()
    return dict(key=key, subject=subject, body=body, created=now.isoformat())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['check', 'test-reminder', 'send'])
    parser.add_argument('--preview-friday', default='')
    parser.add_argument('--run-created-at', default='')
    args = parser.parse_args()
    if args.mode == 'send' and os.environ.get('GITHUB_ACTIONS') == 'true' and not args.run_created_at:
        parser.error('GitHub send requires --run-created-at to reject stale reruns')
    run_created_at = datetime.fromisoformat(args.run_created_at) if args.run_created_at else None
    path = Path(os.environ.get('CALENDAR_MAIL_PATH', '.state/calendar-mail.json'))
    mail = prepare_mail(args.mode, datetime.now(AUCKLAND), args.preview_friday,
                        run_created_at, os.environ.get('GITHUB_RUN_ID'))
    if mail is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        # Refresh the timestamp and content even when a retry uses the same key.
        path.write_text(json.dumps(mail, ensure_ascii=False, indent=2) + '\n')
    if output := os.environ.get('GITHUB_OUTPUT'):
        with open(output, 'a') as stream:
            print(f'ready={str(mail is not None).lower()}', file=stream)


if __name__ == '__main__':
    main()
