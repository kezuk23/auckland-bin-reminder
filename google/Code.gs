// Private configuration lives in Project Settings > Script properties.
function setup() {
  const properties = PropertiesService.getScriptProperties();
  if (!properties.getProperty('KEY')) {
    properties.setProperty('KEY', Utilities.getUuid() + Utilities.getUuid());
  }
  // Request both permissions in the editor before deploying.
  MailApp.getRemainingDailyQuota();
  UrlFetchApp.getRequest('https://www.aucklandcouncil.govt.nz/');
}

function doPost(e) {
  const json = value => ContentService.createTextOutput(JSON.stringify(value))
    .setMimeType(ContentService.MimeType.JSON);
  const config = PropertiesService.getScriptProperties();
  try {
    const request = JSON.parse(e.postData.contents);
    const key = config.getProperty('KEY');
    if (!key || request.key !== key) return json({error: 'Unauthorized'});
    if (request.action === 'lookup') {
      const url = config.getProperty('COUNCIL_URL') || '';
      if (!/^https:\/\/www\.aucklandcouncil\.govt\.nz\/en\/rubbish-recycling\/rubbish-recycling-collections\/rubbish-recycling-collection-days\/\d+\.html$/.test(url) || url !== request.url)
        return json({error: 'Check the property URL in both settings'});
      const response = UrlFetchApp.fetch(url, {muteHttpExceptions: true, followRedirects: false});
      const status = response.getResponseCode();
      if (status !== 200) return json({error: 'Council returned HTTP ' + status});
      return json({html: response.getContentText()});
    }
    if (request.action === 'send' && typeof request.subject === 'string' &&
        request.subject.length <= 160 && typeof request.body === 'string' &&
        request.body.length <= 5000) {
      // No caller can choose or change the recipient.
      const recipient = config.getProperty('RECIPIENT');
      if (!recipient) return json({error: 'Set the RECIPIENT script property'});
      MailApp.sendEmail(recipient, request.subject, request.body);
      return json({accepted: true});
    }
    return json({error: 'Invalid request'});
  } catch (err) {
    return json({error: 'Google service failed. Check deployment permissions and quota.'});
  }
}
