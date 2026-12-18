# Inbox upkeep: an AI files the mail, two boring scripts keep it clean

My Gmail inbox had 2,034 threads in it. Now it has 85, and two short scripts keep it that way. One handles Gmail and Google Drive, the other handles Outlook.com and OneDrive.

The cleanup itself was a one-off, done with Claude and approved by me change by change. This repo is about what came after it. The upkeep is plain rules on a schedule, so a clean inbox doesn't depend on an AI being in a good mood every morning.

Author: Wilson Huynh.

## What it solves

An inbox you've cleaned fills up again within a month. These two scripts sweep it every week (Outlook) or every day (Gmail), by fixed rules, and they never delete anything for good.

## Who it's for

- Anyone with a Gmail or Outlook.com inbox full of promos they never read.
- People building AI helpers who wonder which jobs belong to the AI and which to a plain script.

## Try it in five minutes

Run the tests. They need nothing installed beyond Python 3.10+ and Node 18+, and no network or sign-in:

```
git clone https://github.com/wilsonhuynh1978-cmyk/inbox-upkeep.git
cd inbox-upkeep
python tests/run_tests.py
```

Use it on your own mail:

- **Gmail and Drive:** open script.google.com, click New project and paste in `gmail/tidy.gs`. Put your two Drive folder IDs at the top, then run `preview`. That's a dry run, so it only logs. Then run `setup` to start the schedule, and `teardown` to stop it.
- **Outlook and OneDrive:** register a free app in Azure (personal accounts, public client) and copy `outlook/config.example.json` to `outlook/config.json` with its ID. Then run `pip install -r outlook/requirements.txt` and `python outlook/maintain.py`. That's a dry run too. Add `--apply` when the log looks right.

## Evidence it works

- 14 tests (`tests/`) fake Gmail, Drive and Microsoft Graph. Among other things they prove that a dry run changes nothing, that no mail is ever hard-deleted, that a look-alike domain doesn't pass as a safe sender, and that a photo with the same name but a different hash is kept.
- My own before and after is in [STORY.md](STORY.md). Gmail went from 2,034 threads to 85, and the first Outlook run with `--apply` cleared 14 junk newsletters and moved 7 more out of the inbox.
- Both scripts run on my own accounts: Gmail daily at 7am, Drive on Sundays at 8am, Outlook on Sundays at 8am.

## Words and shape

The words are in [GLOSSARY.md](GLOSSARY.md). The idea is two layers, a **filer** and a **sweeper**:

```mermaid
flowchart LR
  newMail[New mail] --> filer[AI filer: labels by meaning]
  filer --> inbox[Inbox]
  inbox --> sweeper[Sweeper script: fixed rules on a schedule]
  sweeper --> archive[Archive or Newsletters folder]
  sweeper --> review[Left for you to review]
```

- The **filer** is an AI step. Mine is called JEV, and it isn't in this repo. It reads each message and labels it as a receipt, finance mail, a newsletter and so on, which a date rule can't do.
- The **sweeper** is these scripts. Whatever is still sitting in the inbox after a set number of days gets archived or moved. It never removes the filer's labels. When the filer stopped labelling for a day while I was writing this, the sweeper carried on regardless.
- The two **front doors** are `gmail/tidy.gs` (Google Apps Script) and `outlook/maintain.py` (Python and Microsoft Graph).

| | Gmail script | Outlook script |
|---|---|---|
| Runs | Daily at 7am in Google's cloud | Sundays at 8am on a home PC |
| Promos | Promotions and Social older than 14 days are archived | Bulk mail older than 14 days moves to Newsletters |
| Junk | Gmail handles it | Bulk mail in Junk over 3 days old goes to Deleted Items, and a **safe sender** is rescued back to the Inbox |
| Privacy replies | Data-broker replies get a "Privacy requests" label, then are archived once read | Not needed |
| Files | Loose Drive files move into Photos or Documents. Empty and duplicate files are emailed to you as a list | Duplicate camera-roll photos go to the OneDrive recycle bin |

## Limits and safety

- Nothing is hard-deleted. Gmail mail is archived, Outlook mail goes to Deleted Items (a **soft delete**) and files go to the recycle bin. Everything can be undone.
- **Bulk mail** means a message with a List-Unsubscribe header. A real person's email almost never has one, but a shop receipt sometimes does, so receipts you care about belong on the safe-sender list.
- Tidying frees almost no storage. My Google storage stayed at 93% after the cleanup, because 13 of the 15 GB were photos, videos and a phone backup. To free space, start with your biggest videos.
- Gmail asks you to approve the script once, and warns that the app is unverified because it's your own. The Outlook script needs one sign-in by hand, then it reuses a cached token.
- The Gmail script handles at most 2,000 threads per rule per run, to stay inside Google's daily limits. A first run on a very full inbox takes a few days.

## What it does not reveal

No real addresses, app IDs, folder IDs, sender lists or mail content. The configs hold placeholders and example domains, and `config.json`, the token cache and the logs are git-ignored. The data-broker list is a sample of public company domains.

## License and dependencies

MIT. The Gmail script uses only Google Apps Script's built-in services. The Outlook script needs `msal` (MIT) and `requests` (Apache-2.0). The tests use only the Python and Node standard libraries.

## Stands alone

Yes. No paths, servers or calls into anything else of mine. The tests run offline from a clean clone.
