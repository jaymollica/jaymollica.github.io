# Tailored resumes

One file per job, industry, or category of roles. `index.html` at the repo root is the general resume and never changes per application; it is the base for every version here. The conventions, including what may and may not be tailored, are in the "Resumes" section of [STYLEGUIDE.md](../STYLEGUIDE.md).

`manifest.json` lists every version with its kind, who it targets, and its status. The job alert scorer reads it to suggest an existing version for a new opening.

## Workflow

```sh
bin/new-resume --list                                   # what exists
bin/new-resume moma --org "MoMA" --role "Head of Digital" --targets "Museum digital leadership in NYC"
bin/new-resume civic-tech --kind industry --targets "City and state digital service teams, civic tech nonprofits"
# edit resumes/<slug>.html
bin/check-resume resumes/<slug>.html                     # conventions and shared facts vs index.html
# open in a browser, print to PDF as "Jay Mollica - <Organization>.pdf"
bin/resume-status <slug> ready                          # or sent, once you have applied with it
```

Or, from a job alert email, press "Draft a resume": it opens a prefilled issue in the private [job-alerts](https://github.com/jaymollica/job-alerts) repo, whose Draft resume workflow writes the file with Claude under the style guide's rules and opens a pull request here for review. The same can be run by hand from that repo's Actions tab, or locally from a checkout of it:

```sh
python3 draft_resume.py --site ../jaymollica.github.io --slug civic-tech --kind industry --notes "who it is for"
python3 draft_resume.py --site ../jaymollica.github.io --slug moma-head-of-digital --url <posting url> --company MoMA --title "Head of Digital"
```

`_template.html` is the copy source. Keep it in step with `index.html` whenever a shared fact (a date, a title, an organization) changes.

Each version carries a `noindex` meta tag. There is deliberately no public index page linking these; share the direct URL (`https://jaymollica.github.io/resumes/<slug>.html`) or the PDF.
