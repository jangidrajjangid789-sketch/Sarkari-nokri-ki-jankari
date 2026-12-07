
import json
from pathlib import Path
from datetime import datetime, timezone

BASE_DIR = Path(__file__).resolve().parent
SOURCES_FILE = BASE_DIR / "sources.json"
JOBS_FILE = BASE_DIR / "jobs.json"

with SOURCES_FILE.open("r", encoding="utf-8") as file:
    sources_data = json.load(file)

jobs = []

for source in sources_data.get("sources", []):
    jobs.append({
        "title": source["name"] + " - Official Recruitment Updates",
        "department": source["category"],
        "official_url": source["url"],
        "source": source["name"],
        "last_checked": datetime.now(timezone.utc).isoformat()
    })

with JOBS_FILE.open("w", encoding="utf-8") as file:
    json.dump(jobs, file, ensure_ascii=False, indent=2)

print(f"Saved {len(jobs)} official recruitment source links.")
