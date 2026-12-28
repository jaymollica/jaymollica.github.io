# Job alerts

A scheduled search for openings worth a tailored resume. It runs every morning as a GitHub Action, checks the sources in `config.toml`, keeps postings whose title and location pass the filters, asks Claude to score each new one against `profile.md`, and emails the ones that clear the bar. Every posting is emailed at most once: `seen.json` records what has been handled and is committed back to the repo after each run.

## Files

| File | What it is |
|---|---|
| `search.py` | The search. Standard library only, except the optional `anthropic` package for scoring. |
| `draft_resume.py` | Drafts a tailored resume from the template with Claude; run by the Draft resume workflow or by hand. |
| `config.toml` | Sources, title and location filters, scoring threshold, email addresses. |
| `profile.md` | Who the jobs are for and what counts as a fit, in prose, for the scorer. The two tracks (museums, and the pivot outside museums) are defined here. |
| `email_template.html` | The digest layout, styled like the blog newsletter. |
| `seen.json` | Every posting already evaluated, keyed by source id, with a second key per organization and title so the same role seen through two sources is still one posting. Committed by the Action. |
| `requirements.txt` | `anthropic`, for scoring. |
| `../.github/workflows/job-alerts.yml` | The schedule, 13:00 UTC daily, plus a manual run with dry-run and test-email switches. |
| `../.github/workflows/draft-resume.yml` | Turns a "Draft resume:" issue (or a manual run) into a pull request with a drafted resume. |
| `../resumes/manifest.json` | The tailored resumes that exist, with who each targets. The scorer uses it to suggest one. |

## Setting it up

1. **Email.** Add `RESEND_API_KEY` as a repository secret (Settings, Secrets and variables, Actions). The sender in `[email]` must be an address on a domain verified in Resend; the blog already uses Resend, so the same account and domain work. Any SMTP server works instead: set `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS`.
2. **Scoring.** Add `ANTHROPIC_API_KEY` as a secret. Without it the script still runs and emails every keyword match, unscored. The scorer uses Claude Opus 5.6 with server-side refusal fallback turned on; that model needs the Console organization to be on 30-day data retention, which is the default. Expect a run with 20 new postings to cost a few cents.
3. **Try it.** Actions, Job alerts, Run workflow, tick "Send test email". Then run it again with "Dry run" ticked and read the log. Then run it for real.
4. **Add sources.** See the comments in `config.toml`. Any Greenhouse, Lever or Ashby careers page can be watched by its board slug, and any RSS feed can be added. Adzuna gives broad keyword search across aggregated listings with a free developer key.

Local runs:

```sh
pip install -r jobs/requirements.txt       # only for scoring
python3 jobs/search.py --dry-run           # safe: sends nothing, records nothing
python3 jobs/search.py --dry-run --json    # the same, as JSON
RESEND_API_KEY=... python3 jobs/search.py --send-test
```

For a local scored dry run, sign in with `ant auth login` (the Claude Console CLI) or export `ANTHROPIC_API_KEY`.

## The buttons

Every opening in the email carries one or two buttons.

- **Use the … resume** appears when the scorer judged that an existing version in `resumes/manifest.json` already fits. It links to that version on the Pages site. Beside it, a quieter **Draft a new one**.
- **Draft a resume** appears otherwise. It opens a GitHub issue prefilled with the posting URL, organization, title, a suggested file name, a kind (`job`, or `industry`/`category` when the scorer thinks a reusable version would serve better) and the tailoring hint. Edit any line, submit, and the Draft resume workflow writes `resumes/<slug>.html` with Claude under the Resumes rules in `STYLEGUIDE.md`, registers it in the manifest, runs `bin/check-resume`, and opens a pull request that closes the issue. Review the PR, edit on the branch if needed, merge.

Without `ANTHROPIC_API_KEY` the email still shows a Draft button for each opening (no suggestions, since there is no scorer), and the Draft workflow will fail until the key is added.

## How "never twice" works

A posting is written to `seen.json` only after the mail provider accepted the email that carried it. If a send fails, nothing is recorded and the run exits non-zero, so the same postings go out on the next run. Postings that scored below `min_score` are also recorded, so they are not scored again, with `"emailed": false`. Nothing is ever pruned from the file; at a few hundred entries a year it stays small.

Two keys are stored per posting: the source id (`greenhouse:mozilla:8487415`) and a fingerprint of organization and title, so a role that appears on a company board and again on an aggregator is still one alert. Within a run, an organization that posts one listing per region (Mozilla posts "VP, Engineering" in a dozen countries) is collapsed to the best-located listing, New York first, then remote, then anywhere in the US.

## Tuning

- Too much noise: tighten `title_include`, add to `title_exclude`, or raise `min_score`.
- Missing things you would want: loosen `title_include` (the scorer is the real filter; the title filter only keeps the API bill down) or add sources.
- Wrong idea of a fit: edit `profile.md`. The scoring guidance at the bottom maps directly to the 0 to 10 scale.
- A dry run after any change shows what the next real run would send.

## Sources verified on 2026-12-28

Greenhouse (`boards-api.greenhouse.io`), tested with Mozilla and Wikimedia; Remotive (`remotive.com/api`). The museum boards (AAM JobHQ, NEMA) and The Muse, NYFA and Idealist either block automated requests or did not answer, so they are disabled in `config.toml` until you confirm a feed URL in a browser. Lever and Ashby fetchers follow the documented public endpoints but were not exercised against a live board.
