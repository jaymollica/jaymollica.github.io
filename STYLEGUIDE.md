# Style Guide

*Base reference: [Chicago Manual of Style](https://www.chicagomanualofstyle.org/). The rules below are house conventions and take precedence wherever they differ from Chicago (notably: em dashes are spaced and minimized; numbers are spelled out through ten).*

*This is the local copy of the style guide from the jaymollica.com blog repo, with the blog-only material (the social image kit) removed and a resume section added. If a general rule changes there, change it here too.*

## Voice & Tone
Never rewrite words or sentences. If something is grammatically incorrect tell me and suggest an edit without updating any words.

## Grammar & Punctuation
- Oxford comma: yes
- Em dashes: spaced (word — word) but also please refrain as much as possible from suggesting or using em dashes
- Quotation marks and apostrophes:
    - Rendered output should always be curly for prose: dialogue ("…"), quoted phrases ("…"), contractions (don't), possessives (Scott's), scare quotes
    - Use straight quotes only for measurements and units (5'9", 12" pizza), code, and HTML/template attributes
    - Resumes are hand-written HTML with no typographer pass, so type curly characters (or the entities `&rsquo;`, `&ldquo;`, `&rdquo;`) yourself. The existing files use `&rsquo;` for possessives like SFMOMA&rsquo;s.

## Formatting
- Titles and headings: title case. Capitalize the first and last word and all principal words (nouns, pronouns, verbs, adjectives, adverbs). Lowercase articles (a, an, the), coordinating conjunctions (and, but, or, nor, for, so, yet), and prepositions (for, in, on, of, to, at, by, with, etc.) unless they are the first or last word. Example: "New Literalism Comes for Museums"

## Terminology
- AI / A.I. / artificial intelligence <-- use AI and in general we won't use periods in initialisms
- Berkman Klein Center for Internet & Society should always use an ampersand and never use "and"
- Numbers: Spell out (one, two) until ten then use numerals
- use internet not Internet
- use website not web site
- Brand names: should adhere to how brands prefer (SFMOMA, PAMM, NEW INC, NYU, MoMA)

## Accessibility (WCAG 2.1 AA)

### Images
- All images must have alt text
- Decorative images: use `alt=""` and `role="presentation"`
- Informative images: describe the content, not "image of..."

### Links
- External links opening in new tabs must indicate this (use `aria-label="Link text (opens in new tab)"`). See the resume exception below.
- Always include `rel="noopener"` on `target="_blank"` links
- Link text should be descriptive, avoid "click here" or "read more"

### Forms
- All inputs must have associated labels (visible or visually-hidden)
- Use `aria-describedby` to connect inputs to help text or error messages
- Use `aria-live="polite"` on feedback/error message containers

### Structure
- Use semantic HTML (`<main>`, `<nav>`, `<article>`, `<footer>`)
- Maintain logical heading hierarchy (h1 > h2 > h3)
- Navigation should have `aria-label` when there are multiple nav elements

### Color & Contrast
- Text must have 4.5:1 contrast ratio against background (AA standard)
- Don't rely on color alone to convey meaning
- Focus indicators must be visible (2px solid accent color)

### Interactive Elements
- All interactive elements must be keyboard accessible
- Focus order should follow visual order
- Skip link provided for keyboard users

## Resumes

Everything above applies to resumes. The rules below are specific to this repo.

### Files and naming
- `index.html` is the general resume (currently museum and culture focused). It does not change per application. It is the base every tailored version starts from.
- Tailored versions live in `resumes/<slug>.html` and are registered in `resumes/manifest.json` with a kind:
    - `job`: one application. The slug is the organization, lowercase, hyphenated, optionally followed by the role when one organization gets more than one application: `nyc-pit`, `mozilla`, `moma-head-of-digital`.
    - `industry`: a sector you keep applying into, reused across applications: `civic-tech`, `higher-ed`, `media`.
    - `category`: a type of role across sectors: `product-leadership`, `engineering-management`.
- Each manifest entry has a `targets` sentence saying who the version is for. The job alert scorer reads these to suggest an existing version for a new opening, so keep them honest and specific.
- Start a new version with `bin/new-resume <slug> --kind ... --targets "..."`, which copies `resumes/_template.html` and adds the manifest entry. The "Draft a resume" button in a job alert does the same through the Draft resume workflow in the private `job-alerts` repo, with Claude filling in the tailoring, and opens a pull request here. Never copy another tailored version by hand: the template carries the shared markup and the `noindex` meta tag.
- A drafted version is a draft. Read it as you would a stranger's edit: check that nothing was invented and that the tagline and Overview sound like you, then set its `status` in the manifest (`drafting`, `ready`, `sent`, `retired`).
- Tailored versions carry `<meta name="robots" content="noindex">` so search engines show only the general resume. Do not add a public index page that links to them.
- The shared stylesheet is `stylesheets/jay.css`, referenced as `../stylesheets/jay.css` from `resumes/`. Do not add per-resume CSS files; if a version needs a layout change, change the shared Sass in `sass/jay.scss` and recompile.

### What to tailor, and what to leave alone
Tailor by selecting and ordering, not by rewriting. A tailored version should change only:
1. The tagline (the `<h2>` under the name). One line, written as a sentence fragment, no period.
2. The Overview paragraph. Three to five sentences.
3. The Currently paragraph, when it is relevant to the role.
4. Which Highlights appear and in what order. Lead with the one the reader will care about most.
5. Which Skills appear (the section is optional; `index.html` has it commented out). Keep it to 10 or 12 items so the two columns stay even.
6. The order of accomplishments inside each role. The most relevant one goes first.
7. Whether a role's `details` block appears at all. Older or unrelated roles can keep just their `role` block.

Dates, titles, organizations, cities, education, and the wording of existing accomplishments stay identical across every version. If a fact changes, change it in `index.html`, the template, and every live tailored version in the same commit, so the versions never disagree with each other.

### Writing accomplishments
- One accomplishment per `<li>`, wrapped in a `<p>`. One to three sentences.
- Start with a past tense verb for past roles (Led, Architected, Originated, Developed) and a present participle for current ones (Providing, Consulting).
- Include the outcome and, when there is one, the number: "visited by people from over 100 countries in its first year". Numbers in accomplishments follow the general rule: spell out through ten, numerals from 11.
- Avoid stacked adjectives and self-assessment ("innovative", "passionate"). Let the project and the result carry the claim.
- Name the thing. "pamm.org", "Send Me SFMOMA", and "PAMMTV" are more credible than "a website" or "a texting service".
- First person is fine in Overview, Currently, and Highlights ("I won a Webby Award"). Accomplishment bullets drop the subject ("Led the development of…").

### Dates and durations
- Format: `Month YYYY - Month YYYY` or `Month YYYY - present`, with a spaced hyphen and lowercase "present". Years alone for education: `2020 - 2021`.
- Newest first within every section.
- Two titles at one organization share one entry, each with its own `duration` span, newest first (see the PAMM entry).
- A role held twice gets both ranges in one `duration` span separated by `<br>`, in chronological order (see NEW INC).

### Section order
Overview, Currently, Highlights, Selected Skills (optional), Work Experience, Misc., Education. Do not add sections for a single application; fold the content into Highlights or Misc.

### Links in resumes
- Link organization names in `role` blocks to the organization. Link Highlights to the coverage or the project, not to the organization.
- Every external link gets `target="_blank" rel="noopener"`.
- Resume exception to the aria-label rule: resume links do not carry "(opens in new tab)" labels. The page is primarily read as a printed PDF, where the labels add nothing, and every organization name is a link, so the labels would double the screen reader's reading time. Keep link text descriptive instead.
- Keep `href` values bare and current. Check links before sending a version out; a dead link in a resume is worse than no link.

### Print and PDF
- Every version must print to PDF cleanly from Firefox and Chrome at US Letter with default margins. Aim for two pages; three is the limit.
- Print styles live in the `@media print` block at the bottom of `sass/jay.scss`. The screen layout uses floats, which browsers refuse to split across pages, so the print block replaces them. Do not reintroduce floats or `overflow: hidden` inside the print block.
- Keep a `role` block (date, title, organization, city) together with `break-inside: avoid`. Long `details` blocks are allowed to flow across a page but no paragraph or bullet may split.
- Spacing between entries in print is a margin, not padding, because margins are discarded at page breaks and padding is not (see commit `95e02b8`).
- Name the exported PDF `Jay Mollica - <Organization>.pdf`. The browser's "Headers and footers" option should be off.

### Before sending a version
1. Run `bin/check-resume resumes/<slug>.html` (checks the `noindex` tag, stylesheet path, `rel="noopener"`, straight apostrophes in prose, and that shared facts match `index.html`).
2. Open it in a browser, print to PDF, and read the PDF, not the page. Page breaks and the skills grid are where things go wrong.
3. Set its status with `bin/resume-status <slug> ready`, and `sent` once you have applied with it. The job alerts only suggest resumes marked ready or sent.

## Things to Avoid
- Em dashes.
- Self-assessment adjectives in accomplishments.
- Changing shared facts in only one version.
- Copying one tailored version to make another.

## Other Notes
- The job alert feature lives in the private `job-alerts` repo. Its email template follows the blog email look (Impact heading, serif body) so it reads as part of the same system.
