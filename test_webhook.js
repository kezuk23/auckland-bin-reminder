const assert = require('node:assert/strict');
const fs = require('node:fs');
const test = require('node:test');
const vm = require('node:vm');

const source = fs.readFileSync('google/Webhook.gs', 'utf8');

function setup({ failSend = false, busy = false } = {}) {
  const props = new Map([['KEY', 'fake-key'], ['RECIPIENT', 'test@example.invalid']]);
  const messages = [];
  const config = {
    getProperty: key => props.get(key) ?? null,
    setProperty: (key, value) => props.set(key, value),
    deleteProperty: key => props.delete(key),
  };
  const context = vm.createContext({
    PropertiesService: {getScriptProperties: () => config},
    LockService: {getScriptLock: () => ({tryLock: () => !busy, releaseLock() {}})},
    MailApp: {sendEmail(...args) {
      messages.push(args);
      if (failSend) throw Error('Simulated ambiguous mail failure');
    }},
    ContentService: {MimeType: {JSON: 'json'}, createTextOutput: text => ({
      setMimeType: () => text,
    })},
  });
  vm.runInContext(source, context);
  function post(key, overrides = {}) {
    const request = {token: 'fake-key', mail: {
      key, subject: 'Bin collection', body: 'Bins', created: new Date().toISOString(), ...overrides,
    }};
    return JSON.parse(context.doPost({postData: {contents: JSON.stringify(request)}}));
  }
  return {post, messages, props};
}

test('primary, backups and a rerun only send one live email for the same nominal Friday', () => {
  const {post, messages} = setup();
  assert.deepEqual(post('2026-12-25'), {accepted: true, key: '2026-12-25'});
  assert.deepEqual(post('2026-12-25'), {accepted: true, key: '2026-12-25', duplicate: true});
  assert.equal(post('test-123').accepted, true);
  // A preview changes LAST_CALENDAR_KEY but must not erase the weekly receipt.
  assert.equal(post('2026-12-25').duplicate, true);
  assert.equal(post('2027-01-01').accepted, true);
  assert.equal(post('2026-12-25').duplicate, true);
  assert.equal(messages.length, 3); // two distinct weeks and one labelled preview
});

test('an ambiguous send leaves a pending receipt and does not call MailApp again', () => {
  const {post, messages, props} = setup({failSend: true});
  assert.throws(() => post('2026-12-25'), /ambiguous mail failure/);
  assert.equal(props.get('WEBHOOK_2026-12-25'), 'pending');
  assert.deepEqual(post('2026-12-25'), {error: 'Previous delivery unconfirmed'});
  assert.equal(messages.length, 1);
});

test('lock contention and expired payloads do not send', () => {
  const busy = setup({busy: true});
  assert.deepEqual(busy.post('2026-12-25'), {error: 'Busy'});
  assert.equal(busy.messages.length, 0);
  const expired = setup();
  assert.deepEqual(expired.post('2026-12-25', {
    created: new Date(Date.now() - 13 * 3600000).toISOString(),
  }), {error: 'Expired reminder'});
  assert.equal(expired.messages.length, 0);
});
