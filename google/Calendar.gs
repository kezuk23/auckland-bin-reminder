// Keep the recipient private. GitHub publishes only the calendar message.
function deliverCalendar() {
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(5000)) return;
  try {
    const config = PropertiesService.getScriptProperties();
    const response = UrlFetchApp.fetch('https://api.github.com/repos/kezuk23/auckland-bin-reminder/contents/.state/calendar-mail.json?ref=main',
      {headers: {Accept: 'application/vnd.github.raw+json'}, muteHttpExceptions: true});
    if (response.getResponseCode() === 404) return;
    if (response.getResponseCode() !== 200) throw Error('Calendar read failed: ' + response.getResponseCode());
    const mail = JSON.parse(response.getContentText());
    const age = Date.now() - Date.parse(mail.created);
    if (!Number.isFinite(age) || age < 0 || age > 12 * 3600000) return;
    if (!/^(test-[0-9]+|[0-9]{4}-[0-9]{2}-[0-9]{2})$/.test(mail.key)) throw Error('Invalid calendar key');
    if (config.getProperty('LAST_CALENDAR_KEY') === mail.key) return;
    if (config.getProperty('PENDING_CALENDAR_KEY') === mail.key) throw Error('Check Gmail for ambiguous delivery before retrying');
    const recipient = config.getProperty('RECIPIENT');
    if (!recipient) throw Error('Missing recipient');
    config.setProperty('PENDING_CALENDAR_KEY', mail.key);
    MailApp.sendEmail(recipient, mail.subject, mail.body);
    config.setProperty('LAST_CALENDAR_KEY', mail.key);
    config.deleteProperty('PENDING_CALENDAR_KEY');
    console.log('Accepted for delivery: ' + mail.key);
  } finally {
    lock.releaseLock();
  }
}

function enableCalendarDelivery() {
  if (!ScriptApp.getProjectTriggers().some(t => t.getHandlerFunction() === 'deliverCalendar')) {
    ScriptApp.newTrigger('deliverCalendar').timeBased().everyMinutes(5).create();
  }
  deliverCalendar();
}
