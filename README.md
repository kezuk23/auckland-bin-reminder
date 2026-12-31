# Auckland bin reminders

GitHub Actions prepares the Thursday 7 pm Pacific/Auckland email. Rubbish and food scraps follow a weekly Friday cycle. Recycling follows alternate Fridays anchored on 11 December 2026. Holiday moves apply after calculating the bins for the nominal Friday.

**Scheduling and retries:** The primary schedule stays at Thursday 7 pm in
Pacific/Auckland (including NZ daylight saving). Thursday 7:17 pm and Friday
2:17 am are backup attempts, not separate reminders. GitHub can delay or drop
scheduled jobs. A run can deliver from Thursday 7 pm until, but not including,
7 am on its actual collection day (Friday normally, Saturday for the listed
holiday moves). A late same-day reminder asks you to put the bins out now.
An expired run or a stale rerun cannot send for a later week. The original Actions run creation timestamp anchors reruns;
a fresh runner-local payload and explicit readiness output guard the webhook.
All live attempts for a collection use the same nominal Friday as their
idempotency key, including holiday moves. The existing Google web app keeps
per-key sent/pending receipts under a script lock, so a duplicate acknowledgement
is successful without another email. If delivery is unconfirmed, check Gmail
before clearing a pending receipt or attempting recovery.

The summer exceptions in bin_calendar.py follow the [Auckland table](https://www.deets.co.nz/bin-day/auckland), which attributes the dates to [Auckland Council](https://www.aucklandcouncil.govt.nz/en/rubbish-recycling/rubbish-recycling-collections/public-holiday-collections.html). Check newly published holiday schedules and add confirmed moves to MOVED. The calendar cannot detect emergency changes.

GitHub sends the reminder directly to the Google Apps Script web app using the encrypted GOOGLE_BRIDGE secret. Google sends it to the private RECIPIENT address and acknowledges the reminder ID. The five-minute polling job is retired. A pending receipt indicates an ambiguous send; check Gmail before retrying.

Use Actions → Bin reminders → test-reminder to email a preview, or check for a dry run. A change to .github/calendar-preview on main runs a labelled preview for the ISO Friday in that file. The weekly workflow does not use the preview date. The older live lookup code is separate from this workflow.
