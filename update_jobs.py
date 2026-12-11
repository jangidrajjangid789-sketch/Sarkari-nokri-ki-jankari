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
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9,hi;q=0.8",
}

# A specific post/role or a clearly named recruitment notice is required.
POSITIVE = re.compile(
    r"\b(gds|gramin dak sevak|mts|multi.tasking staff|junior engineer|"
    r"stenographer|constable|sub.inspector|staff nurse|"
    r"assistant professor|teacher|librarian|apprentice|"
    r"forest guard|patwari|gram sevak|village development officer|"
    r"scientific officer|clerk|postal assistant|"
    r"direct recruitment|recruitment of|recruitment notification|"
    r"recruitment advertisement|advertisement no\.?|"
    r"applications? invited|vacancies? for|posts? of)\b|"
    r"भर्ती विज्ञप्ति|सीधी भर्ती|रिक्त पद|भर्ती|विज्ञापन संख्या",
    re.I
)

NEGATIVE = re.compile(
    r"online gds recruitment|recruitment rules|gazette|\bforms?\b|reports?|"
    r"answer key|admit card|syllabus|tender|quotation|"
    r"press release|frequently asked questions|\bfaq\b|"
    r"result|cut.off|scrutiny|corrigendum|representation|"
    r"question papers?|schedule for recruitment tests|"
    r"home advertisements|\bnotice board\b",
    re.I
)

GENERIC = re.compile(
    r"^(view|view more|download|click here|read more|pdf|apply|"
    r"vacancies|recruitment|advertisements?|notifications?|notice|notices)$",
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

def valid_notice(title, link):
    text = (title or "").strip()
    path = (urlparse(link).path or "").lower()
    if not text or NEGATIVE.search(text):
        return False
    if any(x in path for x in ("/documents/", "/results", "/answer-key", "/syllabus", "/forms")):
        return False
    return bool(POSITIVE.search(text)) and not GENERIC.fullmatch(text)

def official_domain(link, source_url):
    a = (urlparse(link).hostname or "").lower()
    b = (urlparse(source_url).hostname or "").lower()
    return bool(a and b and (a == b or a.endswith("." + b)))

def nearby_context(anchor):
    # Recruitment portals often place the title, date and Apply/View button
    # in one card or table row, while the link text itself is generic.
    for parent in anchor.parents:
        tag = getattr(parent, "name", None)
        if tag in ("article", "li", "tr", "td", "section", "div"):
            value = re.sub(r"\s+", " ", parent.get_text(" ", strip=True)).strip()
            if 20 <= len(value) <= 700:
                return value
    return ""

def scrape(source, session):
    url = source["url"]
    found = []
    try:
        response = session.get(url, timeout=(15, 35))
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")
        print("SOURCE PAGE:", source["name"], "HTTP", response.status_code,
              "bytes", len(response.content), "links", len(soup.find_all("a", href=True)))
    except Exception as error:
        print("SOURCE ERROR:", source["name"], str(error)[:220])
        return found
  
    # Read linked RSS/Atom feeds when the official page provides them.
    feeds = []
    for tag in soup.find_all("link", href=True):
        kind = (tag.get("type") or "").lower()
        if "rss" in kind or "atom" in kind:
            feeds.append(urljoin(url, tag["href"]))

    print("SOURCE FEEDS:", source["name"], len(feeds))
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

                if valid_notice(title, link):
                    found.append({
                        "title": title[:220],
                        "department": source.get("category", ""),
                        "source": source["name"],
                        "official_url": link,
                        "source_page": feed_url,
                        "last_checked": datetime.now(timezone.utc).isoformat()
                    })

        except Exception as error:
            print("FEED ERROR:", feed_url, str(error)[:150])

    # First read table rows as a unit. Several official portals put the
    # recruitment title in table cells and use generic "View/Apply" link text.
    for row in soup.find_all("tr"):
        row_title = re.sub(r"\s+", " ", row.get_text(" ", strip=True)).strip()
        if not row_title or not POSITIVE.search(row_title) or NEGATIVE.search(row_title):
            continue
        for anchor in row.find_all("a", href=True):
            link = urljoin(url, anchor["href"].strip())
            if not official_domain(link, url) or link.rstrip("/") == url.rstrip("/"):
                continue
            if not valid_notice(row_title, link):
                continue
            found.append({
                "title": row_title[:220],
                "department": source.get("category", ""),
                "source": source["name"],
                "official_url": link,
                "source_page": url,
                "last_checked": datetime.now(timezone.utc).isoformat()
            })

    # Then inspect individual links and their nearby card/article text.
    for anchor in soup.find_all("a", href=True):
        link = urljoin(url, anchor["href"].strip())
        if not official_domain(link, url) or link.rstrip("/") == url.rstrip("/"):
            continue

        title = re.sub(r"\s+", " ", anchor.get_text(" ", strip=True)).strip()
        context = nearby_context(anchor)
        if not valid_notice(title, link) and context:
            title = context
        if not valid_notice(title, link):
            continue

        found.append({
            "title": title[:220],
            "department": source.get("category", ""),
            "source": source["name"],
            "official_url": link,
            "source_page": url,
            "last_checked": datetime.now(timezone.utc).isoformat()
        })

    unique = {}
    for item in found:
        unique[item["official_url"]] = item

    return list(unique.values())
def main():
    config = load_json(SOURCES_FILE, {"sources": []})
    previous = load_json(JOBS_FILE, [])
    if not isinstance(previous, list):
        previous = []

    now = datetime.now(timezone.utc)
    # Drop old navigation/category links and keep only specific post notices.
    by_url = {}
    for job in previous:
        if isinstance(job, dict) and job.get("official_url") and valid_notice(
            job.get("title", ""), job.get("official_url", "")
        ):
            by_url[job["official_url"]] = job

    session = requests.Session()
    session.headers.update(HEADERS)
    discovered_count = 0
    responding_sources = 0

    for source in config.get("sources", []):
        results = scrape(source, session)
        if results:
            responding_sources += 1
        print("SOURCE RESULT:", source["name"], ":", len(results), "specific notices found")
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
        if checked >= cutoff and valid_notice(job.get("title", ""), job.get("official_url", "")):
            final_jobs.append(job)

    final_jobs.sort(key=lambda item: item.get("last_checked", ""), reverse=True)
    save_jobs(final_jobs[:250])
    print("Sources returning specific notices:", responding_sources)
    print("New notice links found:", discovered_count)
    print("Total specific notices saved:", min(len(final_jobs), 250))

if __name__ == "__main__":
    main()
