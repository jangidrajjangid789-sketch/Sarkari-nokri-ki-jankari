import json
import re
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

BASE = Path(__file__).resolve().parent
SOURCES_FILE = BASE / "sources.json"
JOBS_FILE = BASE / "jobs.json"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; SarkariNokriInfoBot/1.0)"
}

POSITIVE = re.compile(
    r"recruitment|vacancy|vacancies|advertisement|"
    r"notification|apprentice|staff nurse|"
    r"junior engineer|multi.tasking|gramin dak|"
    r"selection post|combined graduate|"
    r"भर्ती|रिक्त पद",
    re.I
)

NEGATIVE = re.compile(
    r"result|answer key|admit card|syllabus|"
    r"tender|quotation|press release|"
    r"frequently asked questions|\bfaq\b",
    re.I
)

def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default

def save_jobs(jobs):
    with open(JOBS_FILE, "w", encoding="utf-8") as f:
        json.dump(jobs, f, ensure_ascii=False, indent=2)

def official_domain(link, source_url):
    a = (urlparse(link).hostname or "").lower()
    b = (urlparse(source_url).hostname or "").lower()
    return bool(a and b and (a == b or a.endswith("." + b)))

def scrape(source, session):
    url = source["url"]
    found = []

    try:
        response = session.get(url, timeout=25)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")
    except Exception as error:
        print("SOURCE ERROR:", source["name"], str(error)[:180])
        return found

    # Discover RSS or Atom feeds linked from the page.
    feeds = []
    for tag in soup.find_all("link", href=True):
        if "rss" in tag.get("type", "").lower() or "atom" in tag.get("type", "").lower():
            feeds.append(urljoin(url, tag["href"]))

    for feed_url in feeds[:3]:
        try:
            feed_response = session.get(feed_url, timeout=20)
            feed_response.raise_for_status()
            feed = BeautifulSoup(feed_response.text, "xml")

            for item in feed.find_all(["item", "entry"]):
                title_tag = item.find("title")
                link_tag = item.find("link")
                title = title_tag.get_text(" ", strip=True) if title_tag else ""

                link = ""
                if link_tag:
                    link = link_tag.get("href") or link_tag.get_text(strip=True)
                link = urljoin(feed_url, link)

                if title and link and POSITIVE.search(title) and not NEGATIVE.search(title):
                    found.append({
                        "title": title[:220],
                        "department": source.get("category", ""),
                        "source": source["name"],
                        "official_url": link,
                        "source_page": feed_url,
                        "last_checked": datetime.now(timezone.utc).isoformat()
                    })
        except Exception as error:
            print("FEED ERROR:", feed_url, str(error)[:120])

    # Search links on the official page.
    for anchor in soup.find_all("a", href=True):
        title = re.sub(r"\s+", " ", anchor.get_text(" ", strip=True)).strip()
        link = urljoin(url, anchor["href"].strip())

        if not title or len(title) < 5:
            continue
        if not official_domain(link, url):
            continue
        if not POSITIVE.search(title) or NEGATIVE.search(title):
            continue

        found.append({
            "title": title[:220],
            "department": source.get("category", ""),
            "source": source["name"],
            "official_url": link,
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

    by_url = {}
    now = datetime.now(timezone.utc)

    for job in previous:
        if isinstance(job, dict) and job.get("official_url"):
            by_url[job["official_url"]] = job

    discovered_count = 0

    for source in config.get("sources", []):
        results = scrape(source, session)
        print(source["name"], ":", len(results), "notices found")

        for job in results:
            old = by_url.get(job["official_url"], {})
            job["first_seen"] = old.get("first_seen", now.isoformat())
            by_url[job["official_url"]] = job
            discovered_count += 1

        time.sleep(1)

    cutoff = now - timedelta(days=60)
    final_jobs = []

    for job in by_url.values():
        try:
            checked = datetime.fromisoformat(
                job.get("last_checked", job.get("first_seen", now.isoformat())).replace("Z", "+00:00")
            )
            if checked.tzinfo is None:
                checked = checked.replace(tzinfo=timezone.utc)
        except Exception:
            checked = now

        if checked >= cutoff:
            final_jobs.append(job)

    final_jobs.sort(
        key=lambda x: x.get("last_checked", ""),
        reverse=True
    )

    save_jobs(final_jobs[:250])

    print("Newly found notice links:", discovered_count)
    print("Total saved notices:", min(len(final_jobs), 250))

if __name__ == "__main__":
    main()
