import requests
import re
from datetime import datetime, timedelta
from bs4 import BeautifulSoup
from email.utils import parsedate_to_datetime
from functools import lru_cache

HEADERS = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"}

# ── Hacker News ───────────────────────────────────────────

def fetch_hn_day(date: datetime, max_n: int = 8):
    next_day = date + timedelta(days=1)
    url = (
        f"https://hn.algolia.com/api/v1/search?tags=story"
        f"&numericFilters=created_at_i%3E{int(date.timestamp())},"
        f"created_at_i%3C{int(next_day.timestamp())}"
        f"&hitsPerPage={max_n * 3}"
    )
    try:
        res = requests.get(url, timeout=10).json()
        hits = sorted(res.get("hits", []), key=lambda x: x.get("points", 0), reverse=True)
        stories = []
        for h in hits:
            if h.get("title") and h.get("points", 0) > 10:
                stories.append({
                    "title":       h["title"],
                    "url":         h.get("url", ""),
                    "score":       h.get("points", 0),
                    "by":          h.get("author", ""),
                    "descendants": h.get("num_comments", 0),
                    "source":      "hn",
                    "section":     "other",
                })
                if len(stories) == max_n:
                    break
        return stories
    except Exception:
        return []

def fetch_hn_week():
    today = datetime.now()
    all_days = {}
    for i in range(1, 8):
        day = today - timedelta(days=i)
        max_n = 8 if i <= 3 else 3
        date_str = day.strftime("%Y-%m-%d")
        stories = fetch_hn_day(day, max_n)
        if stories:
            all_days[date_str] = stories
    return all_days

# ── TLDR ─────────────────────────────────────────────────

TLDR_FEEDS = {
    "ai":       "https://bullrich.dev/tldr-rss/ai.rss",
    "dev":      "https://bullrich.dev/tldr-rss/tech.rss",
    "security": "https://bullrich.dev/tldr-rss/devops.rss",
    "design":   "https://bullrich.dev/tldr-rss/design.rss",
    "startup":  "https://bullrich.dev/tldr-rss/founders.rss",
}

def fetch_tldr():
    articles = []
    seen = set()
    for section, feed_url in TLDR_FEEDS.items():
        try:
            res = requests.get(feed_url, headers=HEADERS, timeout=12)
            if res.status_code != 200:
                continue
            soup = BeautifulSoup(res.content, "xml")
            count = 0
            for item in soup.find_all("item"):
                title_tag = item.find("title")
                desc_tag  = item.find("description")
                pub_tag   = item.find("pubDate")
                title = title_tag.get_text(strip=True) if title_tag else ""
                title = re.sub(r'\s*\(\d+\s+minute\s+read\)', '', title).strip()
                desc  = re.sub(r'<[^>]+>', '', desc_tag.get_text(strip=True) if desc_tag else "")[:200]
                url = ""
                link_tag = item.find("link")
                if link_tag: url = link_tag.get_text(strip=True)
                if not url:
                    guid_tag = item.find("guid")
                    if guid_tag: url = guid_tag.get_text(strip=True)
                pub_date = ""
                try:
                    pub_text = pub_tag.get_text(strip=True) if pub_tag else ""
                    pub_date = parsedate_to_datetime(pub_text).strftime("%Y-%m-%d") if pub_text else ""
                except Exception:
                    pass
                if not title or title in seen:
                    continue
                seen.add(title)
                articles.append({
                    "title": title, "url": url, "summary": desc,
                    "date": pub_date, "section": section, "source": "tldr",
                })
                count += 1
                if count >= 6:
                    break
        except Exception:
            continue
    return articles

# ── Skift ─────────────────────────────────────────────────

def guess_travel_cat(title: str, summary: str) -> str:
    t = (title + " " + summary).lower()
    if any(k in t for k in ["airline","flight","aviation","airport","airways"]): return "airline"
    if any(k in t for k in ["hotel","hospitality","accommodation","hilton","marriott","hyatt"]): return "hotel"
    if any(k in t for k in ["booking.com","expedia","airbnb","tripadvisor","ota"]): return "ota"
    if any(k in t for k in ["startup","funding","raises","seed","series a","series b","venture"]): return "startup"
    if any(k in t for k in ["ai","artificial intelligence","llm","generative","chatgpt"]): return "ai"
    if any(k in t for k in ["payment","fintech","wallet","currency"]): return "payment"
    return "other"

def fetch_skift():
    try:
        res = requests.get("https://skift.com/feed/", headers=HEADERS, timeout=12)
        res.raise_for_status()
        soup = BeautifulSoup(res.content, "xml")
        articles = []
        for item in soup.find_all("item"):
            title_tag = item.find("title")
            link_tag  = item.find("link")
            desc_tag  = item.find("description")
            pub_tag   = item.find("pubDate")
            title  = title_tag.get_text(strip=True) if title_tag else ""
            link   = link_tag.get_text(strip=True) if link_tag else ""
            desc   = re.sub(r'<[^>]+>', '', desc_tag.get_text(strip=True) if desc_tag else "")[:300]
            pub_date = ""
            try:
                pub_text = pub_tag.get_text(strip=True) if pub_tag else ""
                pub_date = parsedate_to_datetime(pub_text).strftime("%Y-%m-%d") if pub_text else ""
            except Exception:
                pass
            if not title or not link:
                continue
            articles.append({
                "title": title, "url": link, "summary": desc,
                "date": pub_date, "section": guess_travel_cat(title, desc), "source": "skift",
            })
        return articles
    except Exception:
        return []
