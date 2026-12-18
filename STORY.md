# How the two inboxes got clean

## Gmail: 2,034 threads down to 85

I asked Claude, connected to my Gmail and Drive, to look first and change nothing. Its findings:

- 1,843 of the 2,034 inbox threads were unread promos from 2020 to 2023. None of those senders had emailed since 2023, so there was nothing to unsubscribe from.
- About 40 replies from data brokers, answering my requests to delete my details.
- About 60 Google account alerts I'd already read.
- Three labels with nothing in them.

The plan came to me before anything moved, and every change was something I could undo. Gmail's connector asks for approval on each label change, so archiving 1,843 threads would have meant 1,843 approvals. It did the small jobs first:

- 41 data-broker replies went under a new "Privacy requests" label, out of the inbox.
- 32 read account alerts were archived and the 3 empty labels deleted.
- In Drive, 3 folders were made and 7 files moved. Drive only lets a connector move files it created itself, so the other loose files were left for me.

Then the big one: 1,821 old promos archived. Gmail's first figure of 1,843 was an estimate, and a fresh search afterwards found none left. The inbox ended at 85 threads, all recent and all real.

## Turning it into upkeep

A clean inbox is worth little if it's full again by next month. So the same chat wrote `gmail/tidy.gs`, a Google Apps Script that repeats the useful rules every morning and handles Drive on Sundays.

Two snags along the way:

- Drive wouldn't let the connector create a script project, so Claude set it up in my Chrome instead.
- Google's permission window opened as a separate pop-up that Claude couldn't control. That step had to be me, and I think that's right.

The first preview found 3 promos to archive, 35 Drive files to file away, and 10 empty or duplicate photos to list for me. The schedule went on the same day.

## Outlook: the same idea in Python

Outlook.com and OneDrive got `outlook/maintain.py`, which talks to Microsoft Graph. A dry run comes first by default. On the first real run it moved 14 junk newsletters to Deleted Items and 7 old newsletters from the inbox into a Newsletters folder, and left 12 junk messages for me to look at. Nobody on my safe-sender list was stuck in Junk that day. It runs every Sunday at 8am.

## Three things I learned

1. **Split the work between an AI and a rule.** My AI filer sorts mail by what it is, and a script sweeps by age. While I was writing this up, the filer quietly stopped labelling for a day. The sweeper didn't care.
2. **Tidy isn't the same as space.** After all this, my Google storage still read 93%. Photos, videos and a phone backup took 13 of the 15 GB, and the mail was a rounding error.
3. **Make the safe path the default.** Both scripts do a dry run unless told otherwise, and neither can delete anything for good. That's why I let them run without me watching.
