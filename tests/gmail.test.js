// Tests for gmail/tidy.gs. Google's services are faked, so this runs offline in Node.
// The fakes have no delete or trash methods: if the script ever called one, the test would throw.
'use strict';
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const SRC = fs.readFileSync(path.join(__dirname, '..', 'gmail', 'tidy.gs'), 'utf8');
const DAY = 24 * 60 * 60 * 1000;
const ME = 'me@example.com';

function strict(name, obj) {
  return new Proxy(obj, {
    get(t, k) {
      if (k in t || typeof k === 'symbol') return t[k];
      throw new Error(name + '.' + String(k) + ' is not allowed in this test');
    }
  });
}

function iter(list) {
  let i = 0;
  return { hasNext: () => i < list.length, next: () => list[i++] };
}

// A mailbox where each query has a pile of threads. Archiving or labelling a pile empties it,
// the same way Gmail stops returning a thread once it no longer matches the query.
function fakeGmail(piles) {
  const log = [];
  const labels = {};
  const gmail = strict('GmailApp', {
    search(q, start, max) { return (piles[q] || []).slice(start, start + max); },
    moveThreadsToArchive(threads) {
      log.push(['archive', threads.length]);
      for (const q of Object.keys(piles)) piles[q] = piles[q].filter(t => threads.indexOf(t) === -1);
    },
    getUserLabelByName(n) { return labels[n] || null; },
    createLabel(n) {
      log.push(['createLabel', n]);
      labels[n] = strict('Label', {
        addToThreads(threads) {
          log.push(['label', n, threads.length]);
          for (const q of Object.keys(piles)) if (q.indexOf('-label:') !== -1) piles[q] = piles[q].filter(t => threads.indexOf(t) === -1);
        }
      });
      return labels[n];
    }
  });
  return { gmail, log };
}

function file(name, type, opts) {
  opts = opts || {};
  const f = {
    moves: [],
    getName: () => name,
    getMimeType: () => type,
    getLastUpdated: () => new Date(Date.now() - (opts.daysOld == null ? 30 : opts.daysOld) * DAY),
    getOwner: () => (opts.owner === null ? null : { getEmail: () => opts.owner || ME }),
    getSize: () => (opts.size == null ? 100 : opts.size),
    getUrl: () => 'https://drive.example/' + name,
    moveTo(folder) { f.moves.push(folder.name); }
  };
  return strict('File', f);
}

function load(services) {
  const ctx = Object.assign({ console: { log() {} } }, services);
  vm.createContext(ctx);
  vm.runInContext(SRC + '\n;globalThis.__CONFIG = CONFIG;', ctx, { filename: 'tidy.gs' });
  return ctx;
}

function driveServices(rootFiles, allFiles) {
  const folder = n => ({ name: n });
  return {
    Session: { getEffectiveUser: () => ({ getEmail: () => ME }) },
    MimeType: { GOOGLE_APPS_SCRIPT: 'application/vnd.google-apps.script' },
    DriveApp: strict('DriveApp', {
      getFolderById: id => folder(id),
      getRootFolder: () => ({ getFiles: () => iter(rootFiles) }),
      searchFiles: () => iter(allFiles || [])
    })
  };
}

test('the Gmail rules ask Gmail for inbox mail only', () => {
  const ctx = load({});
  const rules = ctx.gmailRules_();
  assert.strictEqual(rules.length, 4);
  for (const r of rules) assert.match(r.query, /in:inbox/);
  assert.match(rules[2].query, /category:promotions OR category:social/);
  assert.match(rules[2].query, /older_than:14d/);
  assert.match(rules[0].query, /-label:privacy-requests/);
});

test('preview counts but changes nothing', () => {
  const ctx = load({});
  const piles = {};
  for (const r of ctx.gmailRules_()) piles[r.query] = ['t1', 't2'];
  const { gmail, log } = fakeGmail(piles);
  ctx.GmailApp = gmail;
  const out = ctx.tidyGmail_(true);
  assert.deepStrictEqual(log, []);
  assert.strictEqual(out['Promotions and Social archived'], 2);
});

test('a live run labels data-broker replies and archives the rest, in batches of 100', () => {
  const ctx = load({});
  const rules = ctx.gmailRules_();
  const piles = {};
  piles[rules[0].query] = ['b1', 'b2', 'b3'];
  piles[rules[2].query] = Array.from({ length: 250 }, (_, i) => 'p' + i);
  const { gmail, log } = fakeGmail(piles);
  ctx.GmailApp = gmail;
  const out = ctx.tidyGmail_(false);
  assert.strictEqual(out['Data-broker replies labelled'], 3);
  assert.strictEqual(out['Promotions and Social archived'], 250);
  assert.deepStrictEqual(log, [
    ['createLabel', 'Privacy requests'],
    ['label', 'Privacy requests', 3],
    ['archive', 100], ['archive', 100], ['archive', 50]
  ]);
});

test('Drive: only old, own, non-script files move, photos and documents apart', () => {
  const files = [
    file('beach.jpg', 'image/jpeg'),
    file('clip.mp4', 'video/mp4'),
    file('notes.pdf', 'application/pdf'),
    file('draft.pdf', 'application/pdf', { daysOld: 1 }),       // still being worked on
    file('shared.pdf', 'application/pdf', { owner: 'friend@example.com' }),
    file('tidy', 'application/vnd.google-apps.script')          // the script itself
  ];
  const ctx = load(driveServices(files));
  const preview = ctx.tidyDrive_(true);
  assert.deepStrictEqual({ ...preview }, { photos: 2, documents: 1 });
  assert.ok(files.every(f => f.moves.length === 0), 'preview moved a file');

  const moved = ctx.tidyDrive_(false);
  assert.deepStrictEqual({ ...moved }, { photos: 2, documents: 1 });
  assert.deepStrictEqual(files.map(f => f.moves.join()), [
    'PUT-PHOTOS-FOLDER-ID', 'PUT-PHOTOS-FOLDER-ID', 'PUT-DOCUMENTS-FOLDER-ID', '', '', ''
  ]);
});

test('Drive digest lists empty uploads and same-name, same-size copies', () => {
  const all = [
    file('a.jpg', 'image/jpeg', { size: 0 }),
    file('b.jpg', 'image/jpeg', { size: 500 }),
    file('b.jpg', 'image/jpeg', { size: 500 }),
    file('b.jpg', 'image/jpeg', { size: 501 }),
    file('Doc', 'application/vnd.google-apps.document', { size: 0 })
  ];
  const ctx = load(driveServices([], all));
  const d = ctx.driveDigest_();
  assert.deepStrictEqual(Array.from(d.empty, f => f.getName()), ['a.jpg']);
  assert.strictEqual(d.dupes.length, 1);
});
