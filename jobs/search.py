#!/usr/bin/env python3
"""Find new job openings, score them for fit, and email the good ones once.

    python3 jobs/search.py --dry-run        # fetch, filter, score, print; send nothing, record nothing
    python3 jobs/search.py                  # the real run (what the GitHub Action does)
    python3 jobs/search.py --no-score       # skip Claude scoring, email every keyword match
    python3 jobs/search.py --send-test      # send a one-item test email to check delivery

Configuration lives in jobs/config.toml, the fit profile in jobs/profile.md,
and the record of everything already handled in jobs/seen.json. A job is
recorded in seen.json only after the email that carries it was accepted by
the mail provider, so a failed send is retried on the next run and nothing
is ever emailed twice.

Environment:
    ANTHROPIC_API_KEY      fit scoring (optional; without it, keyword matches are emailed unscored)
    RESEND_API_KEY         send through Resend, or
    SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASS    send through any SMTP server
    JOBS_EMAIL_TO, JOBS_EMAIL_FROM                override [email] in config.toml
    ADZUNA_APP_ID, ADZUNA_APP_KEY                 only for adzuna sources
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html
import json
import os
import re
import smtplib
import sys
import tomllib
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from email.message import EmailMessage
from email.utils import parsedate_to_datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
USER_AGENT = "job-alerts/1.0 (+https://github.com/jaymollica/jaymollica.github.io)"
HTTP_TIMEOUT = 30
DESCRIPTION_CHARS = 1500  # how much of a posting the scorer sees

SECTORS = ("museum", "adjacent", "outside")
SECTOR_LABELS = {
    "museum": "Museums and culture",
    "adjacent": "Adjacent: civic, research, open knowledge",
    "outside": "Outside museums",
}
MANIFEST = HERE.parent / "resumes" / "manifest.json"
RESUME_KINDS = ("job", "industry", "category")


def load_manifest() -> list[dict]:
    if not MANIFEST.exists():
        return []
    return json.loads(MANIFEST.read_text(encoding="utf-8")).get("resumes", [])


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-")


def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


# ---------------------------------------------------------------------------
# Model


@dataclass
class Job:
    id: str
    source: str
    title: str
    company: str
    location: str
    url: str
    posted: dt.datetime | None = None
    description: str = ""
    sector: str = "outside"
    score: int | None = None
    fit: str = ""
    hint: str = ""
    resume: str = ""        # slug of an existing tailored resume that fits, or ""
    draft_slug: str = ""    # suggested file name for a new tailored resume
    draft_kind: str = "job"

    @property
    def fingerprint(self) -> str:
        key = f"{_norm(self.company)}|{_norm(self.title)}"
        return "fp:" + hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def _strip_html(s: str) -> str:
    s = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", s or "", flags=re.S | re.I)
    s = re.sub(r"<br\s*/?>|</p>|</li>|</h\d>", "\n", s, flags=re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    s = re.sub(r"[ \t\r\f\v]+", " ", s)
    s = re.sub(r"\n\s*\n+", "\n", s)
    return s.strip()


def _parse_date(value) -> dt.datetime | None:
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        # Lever uses epoch milliseconds.
        ts = value / 1000 if value > 1e11 else value
        return dt.datetime.fromtimestamp(ts, dt.timezone.utc)
    s = str(value).strip()
    for parser in (dt.datetime.fromisoformat, parsedate_to_datetime):
        try:
            d = parser(s.replace("Z", "+00:00"))
            if d.tzinfo is None:
                d = d.replace(tzinfo=dt.timezone.utc)
            return d
        except (ValueError, TypeError, IndexError):
            continue
    return None


# ---------------------------------------------------------------------------
# HTTP


def http_get(url: str, headers: dict | None = None) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})
    with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as resp:
        return resp.read()


def http_json(url: str, headers: dict | None = None):
    return json.loads(http_get(url, {"Accept": "application/json", **(headers or {})}))


def http_post_json(url: str, payload: dict, headers: dict | None = None):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={"User-Agent": USER_AGENT, "Content-Type": "application/json", **(headers or {})},
    )
    with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as resp:
        body = resp.read()
    return json.loads(body) if body else {}


# ---------------------------------------------------------------------------
# Sources


def fetch_greenhouse(src: dict) -> list[Job]:
    board = src["board"]
    data = http_json(f"https://boards-api.greenhouse.io/v1/boards/{urllib.parse.quote(board)}/jobs?content=true")
    jobs = []
    for j in data.get("jobs", []):
        jobs.append(
            Job(
                id=f"greenhouse:{board}:{j['id']}",
                source=src["name"],
                title=j.get("title", ""),
                company=j.get("company_name") or src["name"],
                location=(j.get("location") or {}).get("name", "") or "",
                url=j.get("absolute_url", ""),
                posted=_parse_date(j.get("first_published") or j.get("updated_at")),
                description=_strip_html(html.unescape(j.get("content", ""))),  # escaped HTML
                sector=src.get("sector", "outside"),
            )
        )
    return jobs


def fetch_lever(src: dict) -> list[Job]:
    site = src["site"]
    data = http_json(f"https://api.lever.co/v0/postings/{urllib.parse.quote(site)}?mode=json")
    jobs = []
    for j in data:
        cats = j.get("categories") or {}
        jobs.append(
            Job(
                id=f"lever:{site}:{j['id']}",
                source=src["name"],
                title=j.get("text", ""),
                company=src["name"],
                location=cats.get("location", "") or ", ".join(j.get("workplaceType", "") and [j["workplaceType"]] or []),
                url=j.get("hostedUrl", ""),
                posted=_parse_date(j.get("createdAt")),
                description=(j.get("descriptionPlain") or _strip_html(j.get("description", ""))),
                sector=src.get("sector", "outside"),
            )
        )
    return jobs


def fetch_ashby(src: dict) -> list[Job]:
    org = src["org"]
    data = http_json(f"https://api.ashbyhq.com/posting-api/job-board/{urllib.parse.quote(org)}?includeCompensation=false")
    jobs = []
    for j in data.get("jobs", []):
        if j.get("isListed") is False:
            continue
        loc = j.get("location", "") or ""
        if j.get("isRemote"):
            loc = f"{loc}, Remote".strip(", ")
        jobs.append(
            Job(
                id=f"ashby:{org}:{j['id']}",
                source=src["name"],
                title=j.get("title", ""),
                company=src["name"],
                location=loc,
                url=j.get("jobUrl", ""),
                posted=_parse_date(j.get("publishedAt")),
                description=(j.get("descriptionPlain") or _strip_html(j.get("descriptionHtml", ""))),
                sector=src.get("sector", "outside"),
            )
        )
    return jobs


def fetch_remotive(src: dict) -> list[Job]:
    jobs: dict[str, Job] = {}
    for term in src.get("search", [""]):
        q = urllib.parse.urlencode({"search": term, "limit": src.get("limit", 100)})
        data = http_json(f"https://remotive.com/api/remote-jobs?{q}")
        for j in data.get("jobs", []):
            jid = f"remotive:{j['id']}"
            if jid in jobs:
                continue
            jobs[jid] = Job(
                id=jid,
                source=src["name"],
                title=j.get("title", ""),
                company=j.get("company_name", ""),
                location=j.get("candidate_required_location", "") or "Remote",
                url=j.get("url", ""),
                posted=_parse_date(j.get("publication_date")),
                description=_strip_html(j.get("description", "")),
                sector=src.get("sector", "outside"),
            )
    return list(jobs.values())


def fetch_rss(src: dict) -> list[Job]:
    raw = http_get(src["url"], {"Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml"})
    root = ET.fromstring(raw)
    ns = {"atom": "http://www.w3.org/2005/Atom", "content": "http://purl.org/rss/1.0/modules/content/"}
    jobs = []

    def text(el, *names):
        for n in names:
            found = el.find(n, ns)
            if found is not None and (found.text or "").strip():
                return found.text.strip()
        return ""

    items = root.findall(".//item") or root.findall(".//atom:entry", ns)
    for it in items:
        title = text(it, "title", "atom:title")
        link = text(it, "link", "guid")
        if not link:
            link_el = it.find("atom:link", ns)
            link = (link_el.get("href") if link_el is not None else "") or ""
        guid = text(it, "guid", "atom:id") or link
        if not title or not guid:
            continue
        company = src.get("company", "")
        # Many job feeds title items as "Title - Company" or "Title at Company".
        if not company:
            m = re.match(r"^(.*?)\s+(?:-|–|—|at|\|)\s+(.+)$", title)
            if m:
                title, company = m.group(1).strip(), m.group(2).strip()
        jobs.append(
            Job(
                id="rss:" + hashlib.sha1(guid.encode("utf-8")).hexdigest()[:20],
                source=src["name"],
                title=title,
                company=company or src["name"],
                location=text(it, "location", "{http://www.w3.org/2005/Atom}location"),
                url=link,
                posted=_parse_date(text(it, "pubDate", "atom:published", "atom:updated", "dc:date")),
                description=_strip_html(text(it, "description", "content:encoded", "atom:summary", "atom:content")),
                sector=src.get("sector", "outside"),
            )
        )
    return jobs


def fetch_adzuna(src: dict) -> list[Job]:
    app_id, app_key = os.environ.get("ADZUNA_APP_ID"), os.environ.get("ADZUNA_APP_KEY")
    if not (app_id and app_key):
        log(f"  {src['name']}: skipped, ADZUNA_APP_ID and ADZUNA_APP_KEY are not set")
        return []
    country = src.get("country", "us")
    jobs: dict[str, Job] = {}
    for term in src.get("what", [""]):
        q = urllib.parse.urlencode(
            {
                "app_id": app_id,
                "app_key": app_key,
                "what": term,
                "where": src.get("where", ""),
                "results_per_page": src.get("results_per_page", 50),
                "max_days_old": src.get("max_days_old", 14),
                "content-type": "application/json",
            }
        )
        data = http_json(f"https://api.adzuna.com/v1/api/jobs/{country}/search/1?{q}")
        for j in data.get("results", []):
            jid = f"adzuna:{j['id']}"
            if jid in jobs:
                continue
            jobs[jid] = Job(
                id=jid,
                source=src["name"],
                title=_strip_html(j.get("title", "")),
                company=(j.get("company") or {}).get("display_name", ""),
                location=(j.get("location") or {}).get("display_name", ""),
                url=j.get("redirect_url", ""),
                posted=_parse_date(j.get("created")),
                description=_strip_html(j.get("description", "")),
                sector=src.get("sector", "outside"),
            )
    return list(jobs.values())


FETCHERS = {
    "greenhouse": fetch_greenhouse,
    "lever": fetch_lever,
    "ashby": fetch_ashby,
    "remotive": fetch_remotive,
    "rss": fetch_rss,
    "adzuna": fetch_adzuna,
}


def fetch_all(sources: list[dict]) -> list[Job]:
    jobs: list[Job] = []
    for src in sources:
        if not src.get("enabled", True):
            continue
        fetcher = FETCHERS.get(src.get("type"))
        if fetcher is None:
            log(f"  {src.get('name')}: unknown source type {src.get('type')!r}, skipped")
            continue
        try:
            found = fetcher(src)
        except urllib.error.HTTPError as e:
            log(f"  {src['name']}: HTTP {e.code}, skipped")
            continue
        except (urllib.error.URLError, TimeoutError, ET.ParseError, json.JSONDecodeError, KeyError, ValueError) as e:
            log(f"  {src['name']}: {type(e).__name__}: {e}, skipped")
            continue
        log(f"  {src['name']}: {len(found)} postings")
        jobs.extend(found)
    return jobs


# ---------------------------------------------------------------------------
# Filtering and deduplication


def compile_all(patterns: list[str]) -> list[re.Pattern]:
    return [re.compile(p, re.I) for p in patterns]


def keyword_filter(jobs: list[Job], filters: dict, now: dt.datetime) -> list[Job]:
    inc = compile_all(filters.get("title_include", []))
    exc = compile_all(filters.get("title_exclude", []))
    loc = compile_all(filters.get("location_include", []))
    loc_exc = compile_all(filters.get("location_exclude", []))
    max_age = filters.get("max_age_days")
    kept = []
    for j in jobs:
        if inc and not any(p.search(j.title) for p in inc):
            continue
        if any(p.search(j.title) for p in exc):
            continue
        if loc and j.location and not any(p.search(j.location) for p in loc):
            continue
        if any(p.search(j.location) for p in loc_exc):
            continue
        if max_age and j.posted and (now - j.posted).days > max_age:
            continue
        kept.append(j)
    return kept


def load_seen(path: Path) -> dict:
    if not path.exists():
        return {}
    with path.open("rb") as f:
        return json.load(f)


def save_seen(path: Path, seen: dict) -> None:
    tmp = path.with_suffix(".json.tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(seen, f, indent=2, ensure_ascii=False, sort_keys=True)
        f.write("\n")
    tmp.replace(path)


def unseen(jobs: list[Job], seen: dict, filters: dict | None = None) -> list[Job]:
    """Drop postings already handled, and collapse the same role posted several
    times by one organization (one listing per region) to the best-located one.
    Best means the earliest match in filters.location_include, so New York beats
    remote beats anywhere in the US."""
    loc = compile_all((filters or {}).get("location_include", []))

    def rank(j: Job) -> int:
        for i, p in enumerate(loc):
            if p.search(j.location or ""):
                return i
        return len(loc)

    best: dict[str, Job] = {}
    order: list[str] = []
    for j in jobs:
        if j.id in seen or j.fingerprint in seen:
            continue
        fp = j.fingerprint
        if fp not in best:
            best[fp] = j
            order.append(fp)
        elif rank(j) < rank(best[fp]):
            best[fp] = j
    return [best[fp] for fp in order]


def record(seen: dict, jobs: list[Job], emailed: bool, now: dt.datetime) -> None:
    stamp = now.date().isoformat()
    for j in jobs:
        entry = {
            "first_seen": stamp,
            "title": j.title,
            "company": j.company,
            "url": j.url,
            "emailed": emailed,
        }
        if j.score is not None:
            entry["score"] = j.score
        seen[j.id] = entry
        seen[j.fingerprint] = {"first_seen": stamp, "id": j.id}


# ---------------------------------------------------------------------------
# Fit scoring with Claude

SCORE_SCHEMA = {
    "type": "object",
    "properties": {
        "scores": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "score": {"type": "integer", "minimum": 0, "maximum": 10},
                    "sector": {"type": "string", "enum": list(SECTORS)},
                    "fit": {"type": "string", "description": "One sentence on why this is or is not a fit."},
                    "hint": {"type": "string", "description": "One sentence on what to emphasize in a tailored resume, empty when score is below 6."},
                    "resume": {"type": "string", "description": "Slug of an existing tailored resume that already fits this posting well enough to send, or empty."},
                    "draft_slug": {"type": "string", "description": "Lowercase hyphenated file name for a new tailored resume if one were drafted, such as the organization and role."},
                    "draft_kind": {"type": "string", "enum": list(RESUME_KINDS), "description": "job for a one-off application; industry or category when a reusable resume for this kind of role would serve better."},
                },
                "required": ["id", "score", "sector", "fit", "hint", "resume", "draft_slug", "draft_kind"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["scores"],
    "additionalProperties": False,
}

SYSTEM_PROMPT = """You screen job postings for one person and score how well each fits them.
You are given their profile, then a batch of postings. Score every posting from 0 to 10 using the
profile's scoring guidance, classify its sector (museum, adjacent, outside) as the profile defines
those tracks, and write one plain sentence each for fit and, for scores of 6 and above, a
tailoring hint. Be honest: most postings are not a fit, and a 6 should mean you would tell them
to look. Return exactly one score object per posting id you were given.

You are also given the person's existing tailored resumes, each with a slug and a description of
who it targets. For each posting, set resume to the slug of one that already fits well enough to
send as is, or leave it empty. Always propose a draft_slug for a new version (organization and
role, lowercase, hyphenated) and a draft_kind: job for a one-off, industry or category when the
posting is typical of a sector or role type the person keeps seeing."""


def score_jobs(jobs: list[Job], profile: str, cfg: dict, resumes: list[dict] | None = None) -> bool:
    """Score in place. Returns True if scoring ran for every job."""
    try:
        import anthropic
    except ImportError:
        log("  scoring: the anthropic package is not installed (pip install -r jobs/requirements.txt); skipping")
        return False

    client = anthropic.Anthropic()
    model = cfg.get("model", "claude-opus-5-6")
    batch_size = int(cfg.get("batch_size", 12))
    by_id = {j.id: j for j in jobs}
    complete = True
    resume_list = [
        {"slug": r["slug"], "kind": r.get("kind", "job"), "label": r.get("label", ""), "targets": r.get("targets", "")}
        for r in (resumes or [])
    ]
    known_slugs = {r["slug"] for r in resume_list}

    for start in range(0, len(jobs), batch_size):
        batch = jobs[start : start + batch_size]
        postings = []
        for j in batch:
            postings.append(
                {
                    "id": j.id,
                    "title": j.title,
                    "company": j.company,
                    "location": j.location,
                    "source": j.source,
                    "description": j.description[:DESCRIPTION_CHARS],
                }
            )
        user = (
            "<profile>\n" + profile + "\n</profile>\n\n"
            "<existing_resumes>\n" + json.dumps(resume_list, ensure_ascii=False, indent=1) + "\n</existing_resumes>\n\n"
            "<postings>\n" + json.dumps(postings, ensure_ascii=False, indent=1) + "\n</postings>"
        )
        try:
            response = client.beta.messages.create(
                model=model,
                max_tokens=16000,
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
                output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCORE_SCHEMA}},
                system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": user}],
            )
        except anthropic.AuthenticationError:
            log("  scoring: ANTHROPIC_API_KEY is missing or invalid; skipping")
            return False
        except anthropic.RateLimitError:
            log("  scoring: rate limited after retries; leaving the rest unscored")
            complete = False
            break
        except anthropic.APIStatusError as e:
            log(f"  scoring: API error {e.status_code}: {e.message}; leaving the rest unscored")
            complete = False
            break
        except anthropic.APIConnectionError as e:
            log(f"  scoring: connection error: {e}; leaving the rest unscored")
            complete = False
            break

        if response.stop_reason != "end_turn":
            log(f"  scoring: batch ended with stop_reason={response.stop_reason}; left unscored")
            complete = False
            continue
        text = next((b.text for b in reversed(response.content) if b.type == "text"), "")
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            log("  scoring: unparseable response; batch left unscored")
            complete = False
            continue
        got = set()
        for s in data.get("scores", []):
            j = by_id.get(s.get("id"))
            if j is None:
                continue
            j.score = int(s["score"])
            j.sector = s.get("sector") if s.get("sector") in SECTORS else j.sector
            j.fit = s.get("fit", "")
            j.hint = s.get("hint", "") if j.score >= 6 else ""
            j.resume = s.get("resume", "") if s.get("resume", "") in known_slugs else ""
            j.draft_slug = slugify(s.get("draft_slug", "")) or j.draft_slug
            j.draft_kind = s.get("draft_kind") if s.get("draft_kind") in RESUME_KINDS else "job"
            got.add(j.id)
        missing = [j.id for j in batch if j.id not in got]
        if missing:
            log(f"  scoring: {len(missing)} postings came back without a score")
            complete = False
    return complete


# ---------------------------------------------------------------------------
# Email


def esc(s: str) -> str:
    return html.escape(s or "", quote=True)


def draft_issue_url(j: Job, repo: str) -> str:
    """A prefilled GitHub issue; the Draft resume workflow picks it up."""
    body = "\n".join(
        [
            f"url: {j.url}",
            f"company: {j.company}",
            f"title: {j.title}",
            f"slug: {j.draft_slug or slugify(j.company)}",
            f"kind: {j.draft_kind or 'job'}",
            f"notes: {j.hint}",
            "",
            "Edit the lines above if you like, then submit. A pull request with the draft follows in a few minutes.",
        ]
    )
    q = urllib.parse.urlencode({"title": f"Draft resume: {j.company}, {j.title}"[:200], "body": body})
    return f"https://github.com/{repo}/issues/new?{q}"


def resume_url(slug: str, pages: str) -> str:
    return f"{pages.rstrip('/')}/resumes/{slug}.html"


def button(label: str, url: str, primary: bool = True) -> str:
    style = (
        "display:inline-block; padding:8px 14px; font-family:'IBM Plex Serif', Georgia, serif; font-size:14px; "
        "line-height:16px; text-decoration:none; border:1px solid #000000; "
        + ("background:#000000; color:#ffffff;" if primary else "background:#ffffff; color:#000000;")
    )
    return f'<a href="{esc(url)}" style="{style}">{esc(label)}</a>'


def render_email(jobs: list[Job], cfg: dict, now: dt.datetime, scored: bool, repo_cfg: dict | None = None,
                 resumes: list[dict] | None = None) -> tuple[str, str, str]:
    """Return (subject, html, text)."""
    template = (HERE / "email_template.html").read_text(encoding="utf-8")
    repo_cfg = repo_cfg or {}
    repo = repo_cfg.get("github", "jaymollica/jaymollica.github.io")
    pages = repo_cfg.get("pages", "https://jaymollica.github.io")
    labels = {r["slug"]: (r.get("label") or r["slug"]) for r in (resumes or [])}
    n = len(jobs)
    noun = "opening" if n == 1 else "openings"
    subject = f"{cfg.get('subject_prefix', 'Job alerts')}: {n} new {noun}"
    date = now.strftime("%B %-d, %Y") if os.name != "nt" else now.strftime("%B %d, %Y")

    def sort_key(j: Job):
        return (-(j.score if j.score is not None else -1), j.company.lower(), j.title.lower())

    sections, text_lines = [], []
    for sector in SECTORS:
        group = sorted((j for j in jobs if j.sector == sector), key=sort_key)
        if not group:
            continue
        sections.append(
            f'<tr><td class="px" style="padding: 28px 32px 4px 32px;">'
            f'<h2 style="margin:0; font-family:\'Impact\',\'Haettenschweiler\',\'Arial Narrow Bold\',sans-serif; '
            f'font-weight:normal; text-transform:uppercase; font-size:26px; line-height:28px; color:#000000;">'
            f"{esc(SECTOR_LABELS[sector])}</h2></td></tr>"
        )
        text_lines.append("")
        text_lines.append(SECTOR_LABELS[sector].upper())
        for j in group:
            meta = " · ".join(x for x in (j.company, j.location, j.source if j.source != j.company else "") if x)
            score_html = (
                f'<span style="display:inline-block; min-width:28px; padding:2px 6px; border:1px solid #000; '
                f'font-size:12px; line-height:14px; text-align:center;">{j.score}/10</span> '
                if j.score is not None
                else ""
            )
            fit = f'<p style="margin:6px 0 0 0;">{esc(j.fit)}</p>' if j.fit else ""
            hint = f'<p style="margin:6px 0 0 0; color:#666666;"><i>Resume:</i> {esc(j.hint)}</p>' if j.hint else ""
            posted = f" · posted {j.posted.date().isoformat()}" if j.posted else ""
            draft_url = draft_issue_url(j, repo)
            if j.resume:
                use_url = resume_url(j.resume, pages)
                buttons = (
                    button(f"Use the {labels.get(j.resume, j.resume)} resume", use_url)
                    + "&nbsp;&nbsp;" + button("Draft a new one", draft_url, primary=False)
                )
                text_buttons = [f"  Use resume: {use_url}", f"  Draft new:  {draft_url}"]
            else:
                buttons = button("Draft a resume", draft_url)
                text_buttons = [f"  Draft resume: {draft_url}"]
            buttons_html = f'<div style="margin:10px 0 2px 0;">{buttons}</div>'
            sections.append(
                f'<tr><td class="px" style="padding: 16px 32px 0 32px; font-family:\'IBM Plex Serif\', Georgia, '
                f"'Times New Roman', serif; font-size:16px; line-height:24px; color:#000000;\">"
                f'{score_html}<a href="{esc(j.url)}" style="color:#000000; font-weight:600;">{esc(j.title)}</a>'
                f'<div style="font-size:14px; color:#666666;">{esc(meta)}{esc(posted)}</div>'
                f"{fit}{hint}{buttons_html}</td></tr>"
            )
            score_txt = f"[{j.score}/10] " if j.score is not None else ""
            text_lines.append(f"- {score_txt}{j.title} — {meta}{posted}")
            text_lines.append(f"  {j.url}")
            if j.fit:
                text_lines.append(f"  {j.fit}")
            if j.hint:
                text_lines.append(f"  Resume: {j.hint}")
            text_lines.extend(text_buttons)

    preheader = "; ".join(f"{j.title} at {j.company}" for j in sorted(jobs, key=sort_key)[:3])
    page = (
        template.replace("{{subject}}", esc(subject))
        .replace("{{preheader}}", esc(preheader))
        .replace("{{date}}", esc(date))
        .replace("{{count}}", str(n))
        .replace("{{noun}}", noun)
        .replace("{{sections}}", "\n".join(sections))
    )
    header = f"{subject}\n{date}" + ("" if scored else "\n(unscored: fit scoring was unavailable this run)")
    return subject, page, header + "\n" + "\n".join(text_lines) + "\n"


def send_email(subject: str, html_body: str, text_body: str, cfg: dict) -> str:
    to = os.environ.get("JOBS_EMAIL_TO") or cfg.get("to")
    sender = os.environ.get("JOBS_EMAIL_FROM") or cfg.get("from")
    if not to or not sender:
        raise RuntimeError("email.to and email.from (or JOBS_EMAIL_TO / JOBS_EMAIL_FROM) must be set")

    resend_key = os.environ.get("RESEND_API_KEY")
    if resend_key:
        result = http_post_json(
            "https://api.resend.com/emails",
            {"from": sender, "to": [to], "subject": subject, "html": html_body, "text": text_body},
            {"Authorization": f"Bearer {resend_key}"},
        )
        return f"resend id {result.get('id', '?')}"

    host = os.environ.get("SMTP_HOST")
    if host:
        msg = EmailMessage()
        msg["Subject"], msg["From"], msg["To"] = subject, sender, to
        msg.set_content(text_body)
        msg.add_alternative(html_body, subtype="html")
        port = int(os.environ.get("SMTP_PORT", "587"))
        with smtplib.SMTP(host, port, timeout=HTTP_TIMEOUT) as s:
            s.starttls()
            user, password = os.environ.get("SMTP_USER"), os.environ.get("SMTP_PASS")
            if user:
                s.login(user, password or "")
            s.send_message(msg)
        return f"smtp via {host}"

    raise RuntimeError("no mail provider configured: set RESEND_API_KEY or SMTP_HOST")


# ---------------------------------------------------------------------------
# Main


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default=HERE / "config.toml", type=Path)
    ap.add_argument("--state", default=HERE / "seen.json", type=Path)
    ap.add_argument("--profile", default=HERE / "profile.md", type=Path)
    ap.add_argument("--dry-run", action="store_true", help="fetch, filter and score, but send nothing and record nothing")
    ap.add_argument("--no-score", action="store_true", help="skip fit scoring and email every keyword match")
    ap.add_argument("--limit", type=int, default=0, help="score and email at most this many new postings (0 = all)")
    ap.add_argument("--send-test", action="store_true", help="send a one-item test email and exit")
    ap.add_argument("--json", action="store_true", help="with --dry-run, print the new postings as JSON")
    args = ap.parse_args(argv)

    with args.config.open("rb") as f:
        cfg = tomllib.load(f)
    now = dt.datetime.now(dt.timezone.utc)

    if args.send_test:
        sample = Job(
            id="test:1", source="Test", title="Director of Digital Engagement", company="Example Museum",
            location="New York, NY", url="https://example.org/jobs/1", posted=now,
            description="", sector="museum", score=9, fit="A test posting to confirm email delivery works.",
            hint="Nothing to tailor; this is only a test.",
        )
        sample.draft_slug = "example-museum-director-of-digital-engagement"
        subject, body, text = render_email([sample], cfg.get("email", {}), now, True, cfg.get("repo"), load_manifest())
        log(f"sent test email: {send_email(subject, body, text, cfg.get('email', {}))}")
        return 0

    log("fetching")
    jobs = fetch_all(cfg.get("sources", []))
    log(f"{len(jobs)} postings fetched")

    matched = keyword_filter(jobs, cfg.get("filters", {}), now)
    log(f"{len(matched)} match the title, location and age filters")

    resumes = load_manifest()
    seen = load_seen(args.state)
    new = unseen(matched, seen, cfg.get("filters", {}))
    for j in new:
        j.draft_slug = slugify(j.company) or "draft"
    log(f"{len(new)} not seen before")
    if args.limit:
        new = new[: args.limit]
    if not new:
        log("nothing new; no email sent")
        return 0

    scoring_cfg = cfg.get("scoring", {})
    scored = False
    if scoring_cfg.get("enabled", True) and not args.no_score:
        if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN") or os.environ.get("ANTHROPIC_PROFILE"):
            log(f"scoring {len(new)} postings with {scoring_cfg.get('model', 'claude-opus-5-6')}")
            scored = score_jobs(new, args.profile.read_text(encoding="utf-8"), scoring_cfg, resumes)
        else:
            log("scoring skipped: no ANTHROPIC_API_KEY (or ant sign-in) in the environment")

    min_score = int(scoring_cfg.get("min_score", 6))
    to_send = [j for j in new if j.score is None or j.score >= min_score]
    below = [j for j in new if j.score is not None and j.score < min_score]
    log(f"{len(to_send)} to email, {len(below)} below the score threshold")

    if args.dry_run:
        if args.json:
            print(json.dumps([{**j.__dict__, "posted": j.posted.isoformat() if j.posted else None} for j in new], indent=2, ensure_ascii=False, default=str))
        else:
            for j in sorted(new, key=lambda j: -(j.score if j.score is not None else -1)):
                flag = "SEND" if j in to_send else "skip"
                score = f"{j.score:>2}/10" if j.score is not None else "   --"
                print(f"{flag} {score}  {j.title} — {j.company} ({j.location or 'location n/a'}) [{j.sector}]")
                print(f"              {j.url}")
                if j.fit:
                    print(f"              {j.fit}")
                if j.resume:
                    print(f"              existing resume fits: resumes/{j.resume}.html")
        log("dry run: nothing sent, nothing recorded")
        return 0

    if to_send:
        subject, body, text = render_email(to_send, cfg.get("email", {}), now, scored, cfg.get("repo"), resumes)
        try:
            receipt = send_email(subject, body, text, cfg.get("email", {}))
        except (RuntimeError, urllib.error.URLError, smtplib.SMTPException, OSError) as e:
            log(f"send failed: {e}")
            log("nothing recorded, so these postings will be retried on the next run")
            return 1
        log(f"sent {len(to_send)} postings: {receipt}")
        record(seen, to_send, emailed=True, now=now)

    # Postings judged below the threshold were evaluated; do not evaluate them again.
    record(seen, below, emailed=False, now=now)
    save_seen(args.state, seen)
    log(f"recorded {len(to_send) + len(below)} postings in {args.state.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
