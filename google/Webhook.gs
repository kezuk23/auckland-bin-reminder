// Deployed as the owner's web app. RECIPIENT and KEY are private script properties.
function doPost(e) {
  const reply = data => ContentService.createTextOutput(JSON.stringify(data))
    .setMimeType(ContentService.MimeType.JSON);
  const config = PropertiesService.getScriptProperties();
  let request;
  try { request = JSON.parse(e.postData.contents); }
  catch (_) { return reply({error: 'Invalid JSON'}); }
  if (!request || !config.getProperty('KEY') || request.token !== config.getProperty('KEY'))
    return reply({error: 'Unauthorized'});
  const mail = request.mail;
  if (!mail || !/^(test-[0-9]+|[0-9]{4}-[0-9]{2}-[0-9]{2})$/.test(mail.key) ||
      typeof mail.subject !== 'string' || mail.subject.length > 160 ||
      typeof mail.body !== 'string' || mail.body.length > 5000)
    return reply({error: 'Invalid reminder'});
  const age = Date.now() - Date.parse(mail.created);
  if (!Number.isFinite(age) || age < -60000 || age > 12 * 3600000)
    return reply({error: 'Expired reminder'});
  const lock = LockService.getScriptLock();
  if (!lock.tryLock(5000)) return reply({error:'Busy'});
  try {
    const record = 'WEBHOOK_' + mail.key;
    if (config.getProperty(record) === 'sent' || config.getProperty('LAST_CALENDAR_KEY') === mail.key)
      return reply({accepted:true, key:mail.key, duplicate:true});
    if (config.getProperty(record) || config.getProperty('PENDING_CALENDAR_KEY') === mail.key)
      return reply({error:'Previous delivery unconfirmed'});
    const recipient = config.getProperty('RECIPIENT');
    if (!recipient) return reply({error:'Missing recipient'});
    config.setProperty(record,'pending');
    config.setProperty('PENDING_CALENDAR_KEY',mail.key);
    MailApp.sendEmail(recipient, mail.subject, mail.body);
    config.setProperty(record,'sent');
    config.setProperty('LAST_CALENDAR_KEY',mail.key);
    config.deleteProperty('PENDING_CALENDAR_KEY');
    return reply({accepted:true, key:mail.key});
  } finally { lock.releaseLock(); }
}
