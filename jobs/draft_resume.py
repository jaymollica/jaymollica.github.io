#!/usr/bin/env python3
"""Draft a tailored resume for a job, industry or category with Claude.

    python3 jobs/draft_resume.py --slug mozilla-vp-eng --kind job \\
        --url https://job-boards.greenhouse.io/mozilla/jobs/8487415 \\
        --company Mozilla --title "VP, Engineering" [--notes "..."]
    python3 jobs/draft_resume.py --slug civic-tech --kind industry \\
        --notes "City and state digital service teams and civic tech nonprofits"
    python3 jobs/draft_resume.py --issue-body body.txt     # what the GitHub Action does

Writes resumes/<slug>.html from resumes/_template.html, registers it in
resumes/manifest.json, runs bin/check-resume, and prints a summary. The draft
follows the Resumes section of STYLEGUIDE.md: it tailors by selecting and
reordering, writes a new tagline and Overview, and leaves every shared fact
and every existing accomplishment's wording alone. It is a draft for you to
read, not a finished resume.

Needs ANTHROPIC_API_KEY (or an `ant auth login` sign-in) and the anthropic package.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
TEMPLATE = ROOT / "resumes" / "_template.html"
MANIFEST = ROOT / "resumes" / "manifest.json"
STYLEGUIDE = ROOT / "STYLEGUIDE.md"
PROFILE = HERE / "profile.md"
USER_AGENT = "job-alerts/1.0 (+https://github.com/jaymollica/jaymollica.github.io)"
POSTING_CHARS = 12000
KINDS = ("job", "industry", "category")


def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def strip_html(s: str) -> str:
    s = re.sub(r"<(script|style|nav|footer|header)[^>]*>.*?</\1>", " ", s or "", flags=re.S | re.I)
    s = re.sub(r"<br\s*/?>|</p>|</li>|</h\d>|</div>", "\n", s, flags=re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    s = re.sub(r"[ \t\r\f\v]+", " ", s)
    s = re.sub(r"\n\s*\n+", "\n", s)
    return s.strip()


def fetch_posting(url: str) -> str:
    """Best-effort text of the posting. Greenhouse, Lever and Ashby pages all
    render the description server-side; other sites may return little."""
    if not url:
        return ""
    # Greenhouse job pages have a JSON twin with the full description.
    m = re.match(r"https?://(?:job-boards|boards)\.greenhouse\.io/([^/]+)/jobs/(\d+)", url)
    if m:
        api = f"https://boards-api.greenhouse.io/v1/boards/{m.group(1)}/jobs/{m.group(2)}"
        try:
            data = json.loads(http_get(api, {"Accept": "application/json"}))
            # Greenhouse returns the description as HTML-escaped HTML.
            return strip_html(html.unescape(data.get("content", "")))[:POSTING_CHARS]
        except (urllib.error.URLError, json.JSONDecodeError, TimeoutError):
            pass
    try:
        return strip_html(http_get(url).decode("utf-8", "replace"))[:POSTING_CHARS]
    except (urllib.error.URLError, TimeoutError) as e:
        log(f"could not fetch the posting ({e}); drafting from the title and notes only")
        return ""


def http_get(url: str, headers: dict | None = None) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read()


def styleguide_resume_section() -> str:
    text = STYLEGUIDE.read_text(encoding="utf-8")
    m = re.search(r"^## Resumes\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    return m.group(1).strip() if m else ""


def template_without_comment() -> str:
    src = TEMPLATE.read_text(encoding="utf-8")
    return re.sub(r"\A(<!DOCTYPE html>\n)<!--.*?-->\n", r"\1", src, count=1, flags=re.S)


def parse_issue_body(text: str) -> dict:
    """The email's Draft button opens an issue whose body is `key: value` lines."""
    out = {}
    for line in text.splitlines():
        m = re.match(r"^\s*([a-z_]+)\s*:\s*(.*?)\s*$", line, re.I)
        if m:
            out[m.group(1).lower()] = m.group(2)
    return out


def unique_slug(slug: str) -> str:
    base, n = slug, 2
    while (ROOT / "resumes" / f"{slug}.html").exists():
        slug = f"{base}-{n}"
        n += 1
    return slug


DRAFT_SCHEMA = {
    "type": "object",
    "properties": {
        "html": {"type": "string", "description": "The complete tailored resume HTML document."},
        "tagline": {"type": "string"},
        "summary": {"type": "string", "description": "What was changed and why, in a few sentences, for the pull request."},
        "targets": {"type": "string", "description": "One or two sentences on who this resume is for, for resumes/manifest.json."},
        "notes_for_jay": {"type": "array", "items": {"type": "string"}, "description": "Things the posting asks for that the resume cannot honestly claim, or choices worth a second look."},
    },
    "required": ["html", "tagline", "summary", "targets", "notes_for_jay"],
    "additionalProperties": False,
}

SYSTEM_PROMPT = """You draft tailored versions of one person's resume. You will be given the template HTML
(the general resume with a noindex tag), the house style rules for resumes, a profile of the person,
and the target: a job posting, an industry, or a category of roles.

Produce the complete HTML of the tailored resume. Follow the style rules exactly. In particular:
- Tailor by selecting and reordering. You may write a new tagline (the h2 under the name, a sentence
  fragment with no period) and a new Overview paragraph of three to five sentences, and you may edit
  the Currently paragraph. Everything else is chosen and ordered, not rewritten.
- Keep every date, title, organization, city, link and the wording of every existing accomplishment
  exactly as in the template. Do not invent accomplishments, numbers, skills or employers. If the
  posting asks for something the resume cannot honestly show, list it in notes_for_jay instead.
- You may reorder Highlights and drop ones that do not help. You may reorder the accomplishments
  inside each role and drop a role's details block (keeping its role block). You may uncomment the
  Selected Skills section and choose 10 or 12 items from the skills already present across the
  template and the profile; do not invent skills.
- Keep the document structure, the stylesheet link, the robots noindex meta tag and all attributes.
- Use &rsquo; &ldquo; &rdquo; for apostrophes and quotes in prose, never straight ones.
- No em dashes anywhere.
- Spell out numbers through ten; numerals from 11.
- Write in the person's existing voice: plain, specific, first person in Overview and Highlights."""


def draft(target: dict, posting: str) -> dict:
    try:
        import anthropic
    except ImportError:
        raise SystemExit("the anthropic package is not installed: pip install -r jobs/requirements.txt")

    client = anthropic.Anthropic()
    kind = target["kind"]
    if kind == "job":
        target_text = (
            f"KIND: job application\nORGANIZATION: {target.get('company', '')}\nROLE: {target.get('title', '')}\n"
            f"URL: {target.get('url', '')}\nNOTES: {target.get('notes', '')}\n\nPOSTING:\n{posting or '(not available)'}"
        )
    else:
        target_text = (
            f"KIND: {kind} resume (reused across many applications)\nNAME: {target.get('label') or target['slug']}\n"
            f"WHO IT IS FOR: {target.get('notes', '')}\n"
        )

    user = (
        "<template_html>\n" + template_without_comment() + "\n</template_html>\n\n"
        "<style_rules>\n" + styleguide_resume_section() + "\n</style_rules>\n\n"
        "<profile>\n" + PROFILE.read_text(encoding="utf-8") + "\n</profile>\n\n"
        "<target>\n" + target_text + "\n</target>"
    )

    with client.beta.messages.stream(
        model=os.environ.get("DRAFT_MODEL", "claude-opus-5-6"),
        max_tokens=32000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={"effort": "high", "format": {"type": "json_schema", "schema": DRAFT_SCHEMA}},
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user}],
    ) as stream:
        response = stream.get_final_message()

    if response.stop_reason != "end_turn":
        raise SystemExit(f"drafting stopped early: stop_reason={response.stop_reason}")
    text = next((b.text for b in reversed(response.content) if b.type == "text"), "")
    return json.loads(text)


def register(slug: str, target: dict, targets: str) -> None:
    m = json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() else {"resumes": []}
    if any(r["slug"] == slug for r in m["resumes"]):
        return
    m["resumes"].append(
        {
            "slug": slug,
            "kind": target["kind"],
            "label": target.get("label") or target.get("company") or slug,
            "organization": target.get("company", ""),
            "role": target.get("title", ""),
            "targets": targets,
            "created": dt.date.today().isoformat(),
            "status": "drafting",
            "source_url": target.get("url", ""),
        }
    )
    MANIFEST.write_text(json.dumps(m, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--slug")
    ap.add_argument("--kind", choices=KINDS)
    ap.add_argument("--url", default="")
    ap.add_argument("--company", default="")
    ap.add_argument("--title", default="")
    ap.add_argument("--label", default="")
    ap.add_argument("--notes", default="", help="tailoring hint, or for industry/category: who it is for")
    ap.add_argument("--issue-body", type=Path, help="file holding a GitHub issue body with key: value lines")
    ap.add_argument("--summary-out", type=Path, help="write the pull request body here")
    args = ap.parse_args(argv)

    target = {}
    if args.issue_body:
        target = parse_issue_body(args.issue_body.read_text(encoding="utf-8"))
    for k in ("slug", "kind", "url", "company", "title", "label", "notes"):
        v = getattr(args, k)
        if v:
            target[k] = v
    target.setdefault("kind", "job")
    if target["kind"] not in KINDS:
        target["kind"] = "job"
    if not target.get("slug"):
        base = target.get("company") or target.get("label") or "draft"
        target["slug"] = re.sub(r"[^a-z0-9]+", "-", base.lower()).strip("-") or "draft"
    slug = unique_slug(re.sub(r"[^a-z0-9-]", "", target["slug"].lower()) or "draft")

    posting = fetch_posting(target.get("url", "")) if target["kind"] == "job" else ""
    if posting:
        log(f"posting text: {len(posting)} chars")

    log(f"drafting resumes/{slug}.html ({target['kind']})")
    result = draft(target, posting)

    out = ROOT / "resumes" / f"{slug}.html"
    out.write_text(result["html"].rstrip() + "\n", encoding="utf-8")
    register(slug, target, result.get("targets", ""))

    check = subprocess.run([str(ROOT / "bin" / "check-resume"), str(out)], capture_output=True, text=True)
    check_out = (check.stdout + check.stderr).strip()

    lines = [
        f"Draft resume for **{target.get('company') or target.get('label') or slug}**"
        + (f": {target['title']}" if target.get("title") else ""),
        "",
        f"Kind: {target['kind']}. File: `resumes/{slug}.html`. Tagline: *{result.get('tagline', '')}*",
    ]
    if target.get("url"):
        lines += ["", f"Posting: {target['url']}"]
    lines += ["", "## What changed", "", result.get("summary", "")]
    if result.get("notes_for_jay"):
        lines += ["", "## Worth a look", ""] + [f"- {n}" for n in result["notes_for_jay"]]
    lines += ["", "## bin/check-resume", "", "```", check_out, "```", "",
              "Review the file, print it to PDF, then set its status in `resumes/manifest.json`."]
    summary = "\n".join(lines) + "\n"
    if args.summary_out:
        args.summary_out.write_text(summary, encoding="utf-8")
    print(summary)
    print(f"SLUG={slug}", file=sys.stderr)
    return 0 if check.returncode == 0 else 0  # a failing check is reported, not fatal


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
