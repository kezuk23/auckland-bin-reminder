"""Read live household dates and send Gmail reminders; never extrapolate dates."""
import argparse
import base64
import json
import os
import re
import smtplib
import ssl
from datetime import datetime, timedelta
from email.message import EmailMessage
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup
from curl_cffi import requests

ZONE = ZoneInfo('Pacific/Auckland')
BINS = ('Rubbish', 'Food scraps', 'Recycling')


def parse_dates(html, today):
    soup = BeautifulSoup(html, 'html.parser')
    household = None
    for card in soup.select('.acpl-schedule-card'):
        if re.search(r'\bHousehold collection\b', card.get_text(' ', strip=True), re.I):
            household = card
            break
    if household is None:
        raise ValueError('Household collection card missing; refusing to guess')
    text = household.get_text(' ', strip=True).replace('\ufeff', '')
    found = {}
    for name in BINS:
        matches = re.findall(r'\b' + name + r'\s*:\s*([A-Za-z]+,\s*\d{1,2}\s+[A-Za-z]+)(?:\s+(\d{4}))?', text, re.I)
        if len(matches) != 1:
            raise ValueError(f'Expected one next date for {name}')
        raw, year = matches[0]
        candidates = []
        for y in ([int(year)] if year else [today.year - 1, today.year, today.year + 1]):
            try:
                d = datetime.strptime(f'{raw} {y}', '%A, %d %B %Y').date()
                if d.strftime('%A').lower() == raw.split(',')[0].lower() and 0 <= (d-today).days <= 21:
                    candidates.append(d)
            except ValueError:
                pass
        if len(candidates) != 1:
            raise ValueError(f'Ambiguous, stale or invalid date for {name}')
        found[name] = candidates[0]
    return found


def google_service(action, **fields):
    endpoint, _, key = os.environ['GOOGLE_BRIDGE'].strip().partition('#')
    if not re.fullmatch(r'https://script\.google\.com/macros/s/[A-Za-z0-9_-]+/exec', endpoint) or len(key) < 32:
        raise ValueError('Invalid GOOGLE_BRIDGE configuration')
    payload = json.dumps(dict(action=action, key=key, **fields)).encode()
    request = Request(endpoint, data=payload, headers={'Content-Type': 'application/json'})
    with urlopen(request, timeout=70) as response:
        result = json.load(response)
    if 'error' in result:
        raise RuntimeError(result['error'])
    return result


def fetch_dates(url, today):
    if not re.fullmatch(r'https://www\.aucklandcouncil\.govt\.nz/en/rubbish-recycling/rubbish-recycling-collections/rubbish-recycling-collection-days/\d+\.html', url):
        raise ValueError('COUNCIL_URL must be an Auckland Council property collection URL')
    if os.getenv('GOOGLE_BRIDGE'):
        return parse_dates(google_service('lookup', url=url)['html'], today)
    response = requests.get(url, impersonate='chrome', timeout=45)
    if response.status_code == 200:
        return parse_dates(response.text, today)
    if response.status_code != 406:
        response.raise_for_status()
    print('Council rejected the HTTP client; trying Chromium.')
    from playwright.sync_api import sync_playwright
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=os.sys.platform == 'darwin')
        try:
            page = browser.new_page(locale='en-NZ', timezone_id='Pacific/Auckland')
            navigation = page.goto(url, wait_until='domcontentloaded', timeout=60000)
            print(f'Chromium response: {navigation.status if navigation else 0}; title: {page.title()}')
            page.locator('.acpl-schedule-card').first.wait_for(timeout=30000)
            return parse_dates(page.content(), today)
        finally:
            browser.close()


class State:
    """Persist before sending so an ambiguous SMTP outcome cannot cause retries."""
    def __init__(self):
        self.url = f'https://api.github.com/repos/{os.environ["GITHUB_REPOSITORY"]}/contents/.state/reminders.json'
        self.token = os.environ['GH_TOKEN']
        self.sha = None
        self.data = {}
        try:
            obj = self.request('GET')
            self.sha = obj['sha']
            self.data = json.loads(base64.b64decode(obj['content']))
        except HTTPError as exc:
            if exc.code != 404:
                raise
            # A missing file is expected; verify repository access separately.
            with urlopen(Request(self.url.split('/contents/')[0], headers=self.headers()), timeout=30):
                pass

    def headers(self):
        return {'Authorization': f'Bearer {self.token}', 'Accept': 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28', 'Content-Type': 'application/json'}

    def request(self, method, obj=None):
        req = Request(self.url, data=json.dumps(obj).encode() if obj else None, headers=self.headers(), method=method)
        with urlopen(req, timeout=30) as response:
            return json.load(response)

    def save(self, key, status):
        self.data[key] = status
        payload = {'message': f'Record reminder {key}: {status}', 'content': base64.b64encode(json.dumps(self.data, indent=2).encode()).decode()}
        if self.sha:
            payload['sha'] = self.sha
        obj = self.request('PUT', payload)
        self.sha = obj['content']['sha']


def deliver(subject, body, key):
    state = State()
    status = state.data.get(key)
    if status == 'sent':
        print('Reminder already sent; skipping.')
        return
    if status:
        raise RuntimeError('Previous delivery outcome is uncertain. Check Gmail Sent before editing .state/reminders.json to retry.')
    if os.getenv('GOOGLE_BRIDGE'):
        state.save(key, 'pending')
        if google_service('send', subject=subject, body=body).get('accepted') is not True:
            raise RuntimeError('Google did not confirm email acceptance')
        state.save(key, 'sent')
        print('Google Mail accepted the message.')
        return
    username = os.environ['GMAIL_USERNAME']
    message = EmailMessage()
    message['From'] = username
    message['To'] = os.environ.get('EMAIL_TO') or username
    message['Subject'] = subject
    message['Message-ID'] = f'<auckland-bin-{key}@github-actions.local>'
    message.set_content(body)
    with smtplib.SMTP('smtp.gmail.com', 587, timeout=45) as smtp:
        smtp.ehlo()
        smtp.starttls(context=ssl.create_default_context())
        smtp.ehlo()
        smtp.login(username, ''.join(os.environ['GMAIL_APP_PASSWORD'].split()), initial_response_ok=False)
        state.save(key, 'pending')
        refused = smtp.send_message(message)
        if refused:
            raise RuntimeError('Gmail rejected a recipient')
        state.save(key, 'sent')
    print('Gmail accepted the email. iPhone notification depends on Gmail settings.')


def weekly_message(dates, thursday, url):
    friday = thursday + timedelta(days=1)
    saturday = thursday + timedelta(days=2)
    upcoming = sorted({day for day in dates.values() if day > thursday})
    if not upcoming:
        raise ValueError('Council shows no upcoming collection')
    weekend = [day for day in upcoming if day <= saturday]
    days = weekend or upcoming[:1]
    subject = ('Bin collection moved to Saturday' if days == [saturday]
               else 'Bin collection: ' + ' and '.join(day.strftime('%A') for day in days))
    lines = []
    for day in days:
        bins = ', '.join(name for name, scheduled in dates.items() if scheduled == day)
        evening = 'Thursday night' if day == friday else (day - timedelta(days=1)).strftime('%A night')
        lines.append(f'{day:%A %d %B}: {bins}. Put these out on {evening} or before 7 am on collection day.')
    return subject, '\n\n'.join(lines + ['Auckland Council: ' + url])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--mode', choices=['check', 'send', 'test-email', 'test-reminder'], default='check')
    args = parser.parse_args()
    now = datetime.now(ZONE)
    if args.mode == 'test-email':
        deliver('Bin reminder: GitHub Actions test', 'Your GitHub Actions Gmail connection works. This is a test, not a collection reminder.', f'test-{now.date()}')
        return
    dates = fetch_dates(os.environ['COUNCIL_URL'], now.date())
    print(json.dumps({k: v.isoformat() for k, v in dates.items()}))
    if args.mode == 'check':
        print('Check only: no email sent.')
        return
    if args.mode == 'test-reminder':
        thursday = now.date() - timedelta(days=(now.weekday() - 3) % 7)
        subject, body = weekly_message(dates, thursday, os.environ['COUNCIL_URL'])
        deliver('[Test] ' + subject, 'Preview using the live Council dates, as viewed for '
                + f'Thursday {thursday:%d %B %Y}.\n\n' + body, f'preview-{now.date()}')
        return
    if now.weekday() != 3 or not 19 <= now.hour < 24:
        raise RuntimeError('Reminders are sent on Thursday evening in Auckland')
    subject, body = weekly_message(dates, now.date(), os.environ['COUNCIL_URL'])
    deliver(subject, body, f'weekly-{now.date()}')


if __name__ == '__main__':
    main()
