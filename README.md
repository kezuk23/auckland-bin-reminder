# Auckland bin reminders

A GitHub Actions service that checks Auckland Council's current household collection dates and emails the bins due on Friday or Saturday every Thursday evening. It runs in GitHub's cloud; your computer and Codex can be closed.

## Deployment status

The Thursday schedule is configured. Successful end-to-end delivery is unverified. Council returned HTTP 406 from both Linux and macOS GitHub-hosted runners, including browser requests. Verify the live lookup and Gmail delivery using the manual workflow. Gmail SMTP tests also disconnected during authentication on ports 465 and 587; no test email was accepted. This does not establish that the credential is incorrect. Keep the previous reminder system in use meanwhile.

## Setup
For the Google-hosted lookup and email option, see [Google setup](google/README.md). The manual `test-reminder` mode exercises the complete live path.

This repository can be public: personal configuration belongs only in encrypted repository secrets. In **Settings → Secrets and variables → Actions → New repository secret**, add:

| Secret | Value |
| --- | --- |
| `COUNCIL_URL` | Your address-specific Council collection URL, ending in the assessment number and `.html` |
| `GMAIL_USERNAME` | Gmail address that will send and receive reminders |
| `GMAIL_APP_PASSWORD` | A Google app password created for this service; not your normal account password |

The chat's Gmail connection does not transfer to GitHub Actions. Create the app password yourself at <https://myaccount.google.com/apppasswords> and enter it directly in GitHub's secret form. Google requires two-step verification and some accounts cannot use app passwords. Do not put credentials in code, a commit, an issue or a chat. If app passwords are unavailable, this service needs a different sending configuration, such as Gmail OAuth.

Optionally set the Actions repository **variable** `EMAIL_TO` to deliver to a different address. Otherwise mail goes to `GMAIL_USERNAME`.

1. Open **Actions → Bin reminders → Run workflow** and choose `check`. Confirm that all three live collection dates are correct.
2. Run again with `test-email`. Confirm receipt and an iPhone notification. A Gmail email sent to yourself may not trigger a push notification even when delivery succeeds.
3. The workflow runs every Thursday at **7 pm Pacific/Auckland**. It lists the bins for each confirmed collection day and calls out a Saturday shift. If Council lists a different next day, it reports that date. GitHub may delay the start.
4. Once the cloud lookup and test email both succeed, disable the older Codex automation to avoid two services sending reminders.

Tests: `python -m unittest -v`. Run locally with Python 3.12, `pip install -r requirements.txt`, and `COUNCIL_URL` in the environment. The default `python reminder.py` checks dates without sending email.

## Delivery records and failures

The workflow has `contents: write` only to maintain `.state/reminders.json` in the repository. Runs are serialized. Each collection date is marked `pending` before SMTP transmission, then `sent` after Gmail accepts it. Repeat runs skip sent reminders. A pending entry stops subsequent sends for that date to avoid a duplicate when delivery was ambiguous. To recover, check Gmail Sent for the matching date first: change the entry to `sent` if delivered; otherwise remove it and manually run `send` on Thursday evening Auckland time.

There is an unavoidable small window between saving `pending` and SMTP delivery: if the runner stops there, manual recovery is required. There is no exactly-once delivery guarantee with SMTP. State commits do not retrigger this workflow because it has no push trigger.

Changed/missing layout, stale or implausible dates, HTTP failures and missing credentials fail the workflow rather than guessing. Enable GitHub Actions failure notifications in GitHub's notification settings and review the first few runs. There are no page-content or credential artifacts uploaded. A failed live lookup cannot send a bin reminder; monitor failed runs.

Private repositories use the GitHub Actions minutes allowance for your account; keep spending limits as you prefer. Public repositories can have inactive schedules disabled after 60 days. Review the Actions schedule periodically; GitHub Actions is not an exact-time or guaranteed-delivery scheduler.

## How dates are read

The Council site rejects some ordinary HTTP clients. `curl_cffi` sends browser-compatible HTTP requests, with a Chromium browser fallback when the server returns HTTP 406. Only the card labelled Household collection is parsed. The date's weekday and proximity are validated, including December/January rollover. The service never invents dates from normal weekly or fortnightly patterns and never guesses holiday delays.

References: [workflow schedules](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#onschedule), [Google app passwords](https://support.google.com/accounts/answer/185833).
