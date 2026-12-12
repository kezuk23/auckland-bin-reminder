# Auckland bin reminders

GitHub Actions prepares the Thursday 7 pm Pacific/Auckland email. Rubbish and food scraps follow a weekly Friday cycle. Recycling follows alternate Fridays anchored on 11 December 2026. Holiday moves apply after calculating the bins for the nominal Friday.

The summer exceptions in bin_calendar.py follow the [Auckland table](https://www.deets.co.nz/bin-day/auckland), which attributes the dates to [Auckland Council](https://www.aucklandcouncil.govt.nz/en/rubbish-recycling/rubbish-recycling-collections/public-holiday-collections.html). Check newly published holiday schedules and add confirmed moves to MOVED. The calendar cannot detect emergency changes.

GitHub sends the reminder directly to the Google Apps Script web app using the encrypted GOOGLE_BRIDGE secret. Google sends it to the private RECIPIENT address and acknowledges the reminder ID. The five-minute polling job is retired. A pending receipt indicates an ambiguous send; check Gmail before retrying.

Use Actions → Bin reminders → test-reminder to email a preview, or check for a dry run. A change to .github/calendar-preview on main runs a labelled preview for the ISO Friday in that file. The weekly workflow does not use the preview date. The older live lookup code is separate from this workflow.
