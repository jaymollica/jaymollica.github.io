# jaymollica.github.io

Resume and CV, served by GitHub Pages at <https://jaymollica.github.io/>, plus the tools for tailoring it per application and for finding openings worth applying to.

| Path | What it is |
|---|---|
| `index.html` | The general resume, the one search engines index. Base for every tailored version. |
| `resumes/` | Tailored resumes, one per job, industry or category, created from `resumes/_template.html` and listed in `resumes/manifest.json`. |
| `bin/new-resume` | `bin/new-resume <slug> --kind job|industry|category --targets "..."` copies the template and registers it. `--list` shows what exists. |
| `bin/check-resume` | Checks a tailored version against the conventions and against the shared facts in `index.html`. |
| `jobs/` | Daily job search that scores openings for fit and emails new ones once, with a button per opening to use an existing resume or draft a new one. See `jobs/README.md`. |
| `STYLEGUIDE.md` | House style, copied from the blog repo, with a section on resumes. |
| `sass/jay.scss`, `stylesheets/jay.css` | The one stylesheet, screen and print. Recompile with `sass sass/jay.scss stylesheets/jay.css`. |
| `ad-dash/`, `moma-styles/`, `nyu/` | Older project pages that live on this domain. |

## Tailoring a resume

```sh
bin/new-resume moma --org "MoMA" --role "Head of Digital" --targets "Museum digital leadership in NYC"
# edit resumes/moma.html: tagline, Overview, Highlights order, Skills, accomplishment order
bin/check-resume resumes/moma.html
# open in a browser, print to PDF as "Jay Mollica - MoMA.pdf"
```

What may change between versions, and what must stay identical, is spelled out in the Resumes section of `STYLEGUIDE.md`.

## Job alerts

`jobs/search.py` runs every morning from `.github/workflows/job-alerts.yml`. It needs a `RESEND_API_KEY` secret to send and an `ANTHROPIC_API_KEY` secret to score and to draft. Each opening in the email has a button that either points at an existing tailored resume or opens a prefilled issue; `.github/workflows/draft-resume.yml` turns that issue into a pull request with a drafted resume. Setup steps and tuning are in `jobs/README.md`.
