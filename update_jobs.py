import json
import re
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

BASE_DIR = Path(__file__).resolve().parent
SOURCES_FILE = BASE_DIR / "sources.json"
JOBS_FILE = BASE_DIR / "jobs.json"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; SarkariNokriInfoBot/1.0; +https://github.com/)"
}
POSITIVE = re.compile(
    r"recruitment|vacanc(?:y|ies)|advertisement|notification|"
    r"direct recruitment|engagement|selection post|combined graduate|"
    r"combined higher secondary|staff nurse|junior engineer|"
    r"multi.tasking|gramin dak|gds|apprentice",
    re.I,
)
NEGATIVE = re.compile(
    r"result|answer key|admit card|syllabus|tender|quotation|"
    r"corrigendum|press release|annual report|recruitment rules|"
    r"frequently\\s*asked\\s*questions?|\\bfaq\\b",
    re.I,
)
GENERIC = re.compile(r"^(view|download|click here|read more|pdf|english version|hindi version)$", re.I)

def load_json(path, fallback):
    try:
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return fallback

def clean_text(value):
    return re.sub(r"\s+", " ", value or "").strip()

def is_official_link(link, source_url):
    source_host = (urlparse(source_url).hostname or "").lower()
    link_host = (urlparse(link).hostname or "").lower()
    if not source_host or not link_host:
        return False
    return link_host == source_host or link_host.endswith("." + source_host)

def get_context(anchor):
    for parent in anchor.parents:
        if getattr(parent, "name", None) in ("tr", "li", "article"):
            text = clean_text(parent.get_text(" ", strip=True))
            if 15 <= len(text) <= 1200:
                return text
    parent = anchor.parent
    return clean_text(parent.get_text(" ", strip=True)) if parent else ""

def scrape_source(source, session):
    url = source["url"]
    try:
        response = session.get(url, timeout=30)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")
    except Exception as exc:
        print(f"Could not read {source['name']}: {exc}")
        return []

    found = []
    for anchor in soup.find_all("a", href=True):
        href = urljoin(url, anchor["href"].strip())
        if not is_official_link(href, url):
            continue
        if href.rstrip("/") == url.rstrip("/"):
            continue

        anchor_text = clean_text(anchor.get_text(" ", strip=True))
        context = get_context(anchor)
        combined = clean_text(anchor_text + " " + context)

        if not POSITIVE.search(combined):
            continue
        if NEGATIVE.search(combined) or re.search(r"faq|frequently[-_ ]?asked|frequentlyasked", href, re.I):
            continue
        if GENERIC.match(anchor_text) and not POSITIVE.search(context):
            continue

        title = anchor_text
        if not title or GENERIC.match(title) or len(title) < 5:
            title = context
        title = clean_text(title)
        if len(title) > 220:
            title = title[:217].rstrip() + "..."

        if not title or len(title) < 5:
            continue

        found.append({
            "title": title,
            "department": source["category"],
            "source": source["name"],
            "official_url": href,
            "source_page": url,
            "last_checked": datetime.now(timezone.utc).isoformat()
        })

    return found

def main():
    config = load_json(SOURCES_FILE, {"sources": []})
    previous = load_json(JOBS_FILE, [])
    if not isinstance(previous, list):
        previous = []

    session = requests.Session()
    session.headers.update(HEADERS)

    discovered = []
    successful_pages = 0
    for source in config.get("sources", []):
        results = scrape_source(source, session)
        if results:
            successful_pages += 1
            discovered.extend(results)
        else:
            print(f"No matching recruitment notices found at {source['name']}")
        time.sleep(1)

    # Keep previously discovered notices if a source temporarily blocks scraping.
    by_url = {}
    now = datetime.now(timezone.utc)
    for job in previous:
        if (isinstance(job, dict) and job.get("official_url")
                and not str(job.get("title", "")).lower().endswith(" - official recruitment updates")
                and not re.search(r"frequently\\s*asked\\s*questions?|\\bfaq\\b", str(job.get("title", "")), re.I)
                and not re.search(r"faq|frequently[-_ ]?asked|frequentlyasked", str(job.get("official_url", "")), re.I)):
            by_url[job["official_url"]] = job

    for job in discovered:
        old = by_url.get(job["official_url"], {})
        job["first_seen"] = old.get("first_seen", now.isoformat())
        by_url[job["official_url"]] = job

    # Retain older entries for 60 days after their last successful observation.
    cutoff = now - timedelta(days=60)
    jobs = []
    for job in by_url.values():
        try:
            last_seen = datetime.fromisoformat(job.get("last_checked", job.get("first_seen", now.isoformat())).replace("Z", "+00:00"))
        except Exception:
            last_seen = now
        if last_seen.tzinfo is None:
            last_seen = last_seen.replace(tzinfo=timezone.utc)
        if last_seen >= cutoff:
            jobs.append(job)

    jobs.sort(key=lambda item: item.get("last_checked", ""), reverse=True)
    with JOBS_FILE.open("w", encoding="utf-8") as f:
        json.dump(jobs[:250], f, ensure_ascii=False, indent=2)

    print(f"Checked {len(config.get('sources', []))} official sources; found {len(discovered)} notice links.")
    print(f"Saved {min(len(jobs), 250)} notice records.")
    if successful_pages == 0:
        print("WARNING: no source returned matching notices; previous records were preserved where possible.")

if __name__ == "__main__":
    main()
