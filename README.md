# jaymollica.github.io

Resume and CV, served by GitHub Pages at <https://jaymollica.github.io/>, plus the tools for tailoring it per application. The job search that feeds it lives in the private [job-alerts](https://github.com/jaymollica/job-alerts) repo.

| Path | What it is |
|---|---|
| `index.html` | The general resume, the one search engines index. Base for every tailored version. |
| `resumes/` | Tailored resumes, one per job, industry or category, created from `resumes/_template.html` and listed in `resumes/manifest.json`. |
| `bin/new-resume` | `bin/new-resume <slug> --kind job|industry|category --targets "..."` copies the template and registers it. `--list` shows what exists. |
| `bin/check-resume` | Checks a tailored version against the conventions and against the shared facts in `index.html`. |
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

The daily job search, its filters, the fit profile and the drafting workflow are in the private [job-alerts](https://github.com/jaymollica/job-alerts) repo, so none of that is published with the site. That repo reads `resumes/manifest.json` from here to know which tailored versions exist, and its Draft resume workflow opens pull requests here with new drafts. Nothing in this repo needs a secret.
