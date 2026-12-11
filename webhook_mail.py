"""Send the runner's unpublished calendar message to the configured Google web app."""
import json
import os
import re
from pathlib import Path
from urllib.request import Request, urlopen

def main():
    endpoint, _, token = os.environ.get('GOOGLE_BRIDGE', '').strip().partition('#')
    if not re.fullmatch(r'https://script\.google\.com/macros/s/[A-Za-z0-9_-]+/exec', endpoint) or len(token) < 32:
        raise SystemExit('Set the GOOGLE_BRIDGE repository secret to the deployment URL, #, and private key')
    mail = json.loads(Path('.state/calendar-mail.json').read_text())
    if mail['key'].startswith('test-'):
        mail['subject'] = '[Webhook test ' + mail['key'][5:] + '] ' + mail['subject'].removeprefix('[Test] ')
    payload = json.dumps({'token': token, 'mail': mail}).encode()
    req = Request(endpoint, data=payload, headers={'Content-Type':'application/json'})
    with urlopen(req, timeout=75) as response:
        result = json.load(response)
    if result.get('accepted') is not True or result.get('key') != mail['key']:
        raise SystemExit('Google did not acknowledge this reminder')
    print('Google accepted ' + mail['key'])

if __name__ == '__main__':
    main()
