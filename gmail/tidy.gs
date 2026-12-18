/**
 * Inbox and Drive tidy-up (Google Apps Script).
 * It only archives, labels and moves. It never deletes or trashes anything.
 *
 * To switch it on:
 * 1. Make two folders in My Drive (Photos, Documents) and paste their IDs below.
 * 2. Run preview() and read the log to see what it would do. Nothing changes.
 * 3. Run setup() once. Mail is tidied every morning at 7 and Drive every Sunday at 8.
 * To switch it off, run teardown().
 */

const CONFIG = {
  promoDays: 14,   // archive Promotions and Social mail older than this many days
  alertDays: 7,    // archive Google account alerts you've read, older than this
  privacyDays: 7,  // archive data-broker replies you've read, older than this
  driveDays: 7,    // only move loose Drive files nobody has changed for this many days
  privacyLabel: 'Privacy requests',
  photosFolderId: 'PUT-PHOTOS-FOLDER-ID',
  documentsFolderId: 'PUT-DOCUMENTS-FOLDER-ID',
  // Senders that answer data-removal requests. Add the ones you write to.
  privacySenders: [
    'rocketreach.co', 'intelius.com', 'pipl.com', 'lusha.com',
    'apollo.io', 'hunter.io', 'truthfinder.com', 'instantcheckmate.com'
  ],
  weeklyEmail: true // send yourself a short Sunday summary of empty and duplicate Drive files
};

// ---------- Scheduled jobs ----------

function dailyGmail() {
  const result = tidyGmail_(false);
  console.log(JSON.stringify(result));
}

function weeklyDrive() {
  const moved = tidyDrive_(false);
  const digest = driveDigest_();
  console.log(JSON.stringify({ moved: moved, empty: digest.empty.length, duplicates: digest.dupes.length }));
  if (CONFIG.weeklyEmail && (moved.photos + moved.documents + digest.empty.length + digest.dupes.length) > 0) {
    sendDigest_(moved, digest);
  }
}

// ---------- Run these by hand ----------

/** Shows what the script would do. Changes nothing. */
function preview() {
  console.log('Gmail, threads that would change: ' + JSON.stringify(tidyGmail_(true)));
  console.log('Drive, loose files that would move: ' + JSON.stringify(tidyDrive_(true)));
  const d = driveDigest_();
  console.log('Drive, empty files to look at: ' + d.empty.map(f => f.getName()).join(', '));
  console.log('Drive, duplicate files to look at: ' + d.dupes.map(f => f.getName()).join(', '));
}

/** Switches on the schedule. Safe to run again. */
function setup() {
  teardown();
  ScriptApp.newTrigger('dailyGmail').timeBased().everyDays(1).atHour(7).create();
  ScriptApp.newTrigger('weeklyDrive').timeBased().onWeekDay(ScriptApp.WeekDay.SUNDAY).atHour(8).create();
  console.log('Schedule on: Gmail daily at 7am, Drive on Sundays at 8am.');
}

/** Switches off the schedule. */
function teardown() {
  ScriptApp.getProjectTriggers()
    .filter(t => ['dailyGmail', 'weeklyDrive'].indexOf(t.getHandlerFunction()) !== -1)
    .forEach(t => ScriptApp.deleteTrigger(t));
}

// ---------- Gmail ----------

function gmailRules_() {
  const labelQuery = 'label:' + CONFIG.privacyLabel.toLowerCase().replace(/ /g, '-');
  return [
    { name: 'Data-broker replies labelled',
      query: 'in:inbox from:(' + CONFIG.privacySenders.join(' OR ') + ') -' + labelQuery,
      label: CONFIG.privacyLabel },
    { name: 'Data-broker replies archived',
      query: labelQuery + ' in:inbox -is:unread older_than:' + CONFIG.privacyDays + 'd' },
    { name: 'Promotions and Social archived',
      query: 'in:inbox (category:promotions OR category:social) older_than:' + CONFIG.promoDays + 'd' },
    { name: 'Google account alerts archived',
      query: 'in:inbox -is:unread from:(noreply-accounts@google.com OR no-reply@accounts.google.com) older_than:' + CONFIG.alertDays + 'd' }
  ];
}

function tidyGmail_(dryRun) {
  const result = {};
  gmailRules_().forEach(rule => {
    if (dryRun) {
      result[rule.name] = GmailApp.search(rule.query, 0, 500).length;
      return;
    }
    let total = 0;
    for (let i = 0; i < 20; i++) { // at most 2,000 threads per rule per run
      const threads = GmailApp.search(rule.query, 0, 100);
      if (!threads.length) break;
      if (rule.label) {
        const label = GmailApp.getUserLabelByName(rule.label) || GmailApp.createLabel(rule.label);
        label.addToThreads(threads);
      } else {
        GmailApp.moveThreadsToArchive(threads);
      }
      total += threads.length;
    }
    result[rule.name] = total;
  });
  return result;
}

// ---------- Drive ----------

/** Moves loose files at the top of My Drive into Photos or Documents. */
function tidyDrive_(dryRun) {
  const me = Session.getEffectiveUser().getEmail();
  const photos = DriveApp.getFolderById(CONFIG.photosFolderId);
  const documents = DriveApp.getFolderById(CONFIG.documentsFolderId);
  const cutoff = Date.now() - CONFIG.driveDays * 24 * 60 * 60 * 1000;
  const moved = { photos: 0, documents: 0 };
  const files = DriveApp.getRootFolder().getFiles();
  while (files.hasNext()) {
    const f = files.next();
    const type = f.getMimeType();
    if (type === MimeType.GOOGLE_APPS_SCRIPT) continue; // leave scripts, including this one
    if (f.getLastUpdated().getTime() > cutoff) continue; // leave files you're still working on
    const owner = f.getOwner();
    if (!owner || owner.getEmail() !== me) continue; // only your own files
    const isMedia = type.indexOf('image/') === 0 || type.indexOf('video/') === 0;
    if (!dryRun) f.moveTo(isMedia ? photos : documents);
    if (isMedia) moved.photos++; else moved.documents++;
  }
  return moved;
}

/** Finds empty uploads and exact duplicates (same name and size). Changes nothing. */
function driveDigest_() {
  const seen = {};
  const empty = [];
  const dupes = [];
  const it = DriveApp.searchFiles("'me' in owners and trashed = false and mimeType != 'application/vnd.google-apps.folder'");
  while (it.hasNext()) {
    const f = it.next();
    if (f.getMimeType().indexOf('application/vnd.google-apps') === 0) continue; // Google Docs report no size
    const size = f.getSize();
    if (size === 0) { empty.push(f); continue; }
    const key = f.getName() + '|' + size;
    if (seen[key]) dupes.push(f); else seen[key] = true;
  }
  return { empty: empty, dupes: dupes };
}

function sendDigest_(moved, digest) {
  const lines = [];
  lines.push('Moved ' + moved.photos + ' files into Photos and ' + moved.documents + ' into Documents.');
  if (digest.empty.length) {
    lines.push('', 'Empty files (probably failed uploads), worth trashing:');
    digest.empty.forEach(f => lines.push('- ' + f.getName() + ' ' + f.getUrl()));
  }
  if (digest.dupes.length) {
    lines.push('', 'Exact duplicates (same name and size as another file), worth trashing:');
    digest.dupes.forEach(f => lines.push('- ' + f.getName() + ' ' + f.getUrl()));
  }
  lines.push('', 'Nothing was deleted. To stop these emails, set weeklyEmail to false in the script.');
  MailApp.sendEmail(Session.getEffectiveUser().getEmail(), 'Weekly Drive tidy-up', lines.join('\n'));
}
