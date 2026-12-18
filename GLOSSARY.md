# Glossary

- **Filer**: an AI step that reads each new message and labels it by what it is (receipt, finance, newsletter). It's good at meaning and needs a model to run. Not in this repo.
- **Sweeper**: a plain script that runs on a schedule and moves whatever still matches a fixed rule, such as "promo older than 14 days". It's the same every run and needs no AI.
- **Dry run**: a run that only logs what it would do. `preview()` in the Gmail script, and `maintain.py` without `--apply`.
- **Safe sender**: a domain or exact address you trust. The Outlook script rescues these from Junk and never moves them out of the Inbox. A subdomain counts, but a look-alike domain doesn't.
- **Bulk mail**: a message with a List-Unsubscribe header, which is how mailing lists mark themselves.
- **Soft delete**: moving something to Deleted Items or the recycle bin, where it can still be restored. Neither script deletes anything for good.
- **Front door**: a file you run directly. Here there are two: `gmail/tidy.gs` and `outlook/maintain.py`.
