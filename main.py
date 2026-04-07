import os, re, json, sqlite3, hashlib, time
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from threading import Lock

import requests
from bs4 import BeautifulSoup
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
import anthropic

# ── Config ────────────────────────────────────────────────
BASE_DIR     = os.path.dirname(os.path.abspath(__file__))
FRONTEND_DIR = os.path.join(BASE_DIR, "frontend")
DB_PATH      = os.path.join(BASE_DIR, "cache.db")
HEADERS      = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"}

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")

@app.get("/")
def root():
    return FileResponse(os.path.join(FRONTEND_DIR, "index.html"))

# ══════════════════════════════════════════════════════════
# In-memory news cache (TTL = 1 hour)
# ══════════════════════════════════════════════════════════
_news_cache: dict = {}
_news_lock = Lock()

def get_news_cache(key: str):
    with _news_lock:
        entry = _news_cache.get(key)
        if entry and time.time() - entry["ts"] < 3600:
            return entry["data"]
    return None

def set_news_cache(key: str, data):
    with _news_lock:
        _news_cache[key] = {"data": data, "ts": time.time()}

# ══════════════════════════════════════════════════════════
# SQLite — AI cache only
# ══════════════════════════════════════════════════════════
def _db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.execute("""CREATE TABLE IF NOT EXISTS ai_cache (
        key TEXT PRIMARY KEY, title_zh TEXT, explain TEXT,
        implications TEXT, category TEXT, created_at REAL)""")
    conn.commit()
    return conn

def _key(title, url): return hashlib.md5(f"{title}{url}".encode()).hexdigest()

def get_ai_cache(title, url):
    try:
        conn = _db()
        row = conn.execute(
            "SELECT title_zh,explain,implications,category FROM ai_cache WHERE key=?",
            (_key(title, url),)).fetchone()
        conn.close(); return row
    except: return None

def set_ai_cache(title, url, title_zh, explain, implications, category):
    try:
        conn = _db()
        conn.execute("INSERT OR REPLACE INTO ai_cache VALUES (?,?,?,?,?,?)",
            (_key(title,url), title_zh, explain, implications, category, time.time()))
        conn.commit(); conn.close()
    except: pass

# ══════════════════════════════════════════════════════════
# Category
# ══════════════════════════════════════════════════════════
VALID_CATS = {"ai","startup","security","dev","science","design","other"}

def guess_category(title):
    t = title.lower()
    if any(k in t for k in ["ai","llm","gpt","claude","gemini","openai","neural"]): return "ai"
    if any(k in t for k in ["startup","funding","ipo","raise","billion","valuation"]): return "startup"
    if any(k in t for k in ["hack","security","vuln","breach","exploit","malware"]): return "security"
    if any(k in t for k in ["rust","python","javascript","linux","open source","github"]): return "dev"
    if any(k in t for k in ["science","physics","biology","climate","space","nasa"]): return "science"
    if any(k in t for k in ["design","ux","ui","branding","figma"]): return "design"
    return "other"

# ══════════════════════════════════════════════════════════
# AI explain
# ══════════════════════════════════════════════════════════
def explain_story(title, url, api_key, existing_summary=""):
    cached = get_ai_cache(title, url)
    if cached: return cached[0], cached[1], cached[2], cached[3]

    client = anthropic.Anthropic(api_key=api_key, timeout=40.0)
    hint   = f"\n已有摘要：{existing_summary}" if existing_summary else ""
    prompt = f"""你是科技新闻解说员，解读以下新闻。

标题：{title}{hint}
{('链接：'+url) if url else ''}

严格按以下格式输出，保留标记：

[TITLE]
翻译成简洁中文标题（10字以内，无引号）

[CATEGORY]
从以下选一个（只输出英文key）：ai/startup/security/dev/science/design/other

[EXPLAIN]
2-3句通俗解释：是什么，为何受关注。

[IMPLICATIONS]
2-3句：对普通人有何实际影响？"""

    for attempt in range(3):
        try:
            msg = client.messages.create(
                model="claude-haiku-4-5-20251001", max_tokens=600,
                messages=[{"role":"user","content":prompt}])
            text = msg.content[0].text

            def extract(tag, nexts):
                if f"[{tag}]" not in text: return ""
                part = text.split(f"[{tag}]")[1]
                for nt in nexts:
                    if f"[{nt}]" in part: part = part.split(f"[{nt}]")[0]
                return part.strip().split("\n")[0].strip() if tag in ["TITLE","CATEGORY"] else part.strip()

            title_zh     = extract("TITLE",       ["CATEGORY","EXPLAIN","IMPLICATIONS"]) or title
            category     = extract("CATEGORY",    ["EXPLAIN","IMPLICATIONS"]).lower().strip()
            explain      = extract("EXPLAIN",     ["IMPLICATIONS"])
            implications = extract("IMPLICATIONS",["XXXXXX"])
            if category not in VALID_CATS: category = guess_category(title)

            set_ai_cache(title, url, title_zh, explain, implications, category)
            return title_zh, explain, implications, category
        except Exception as e:
            if attempt < 2: time.sleep(2**attempt)
            else: raise e

# ══════════════════════════════════════════════════════════
# Fetchers
# ══════════════════════════════════════════════════════════
def _enrich(items):
    for s in items:
        cached = get_ai_cache(s["title"], s.get("url",""))
        if cached:
            s["title_zh"], s["explain"], s["implications"], s["category"] = cached
    return items

def fetch_hn_day(date, max_n=8):
    next_day = date + timedelta(days=1)
    url = (f"https://hn.algolia.com/api/v1/search?tags=story"
           f"&numericFilters=created_at_i%3E{int(date.timestamp())},"
           f"created_at_i%3C{int(next_day.timestamp())}&hitsPerPage={max_n*3}")
    try:
        res = requests.get(url, timeout=10).json()
        hits = sorted(res.get("hits",[]), key=lambda x: x.get("points",0), reverse=True)
        stories = []
        for h in hits:
            if h.get("title") and h.get("points",0) > 10:
                stories.append({"title":h["title"],"url":h.get("url",""),
                    "score":h.get("points",0),"by":h.get("author",""),
                    "descendants":h.get("num_comments",0),"source":"hn","section":"other"})
                if len(stories) == max_n: break
        return stories
    except: return []

def fetch_hn_week():
    cached = get_news_cache("hn")
    if cached: return cached
    today = datetime.now()
    all_days = {}
    for i in range(1, 8):
        day = today - timedelta(days=i)
        max_n = 8 if i <= 3 else 3
        date_str = day.strftime("%Y-%m-%d")
        stories = fetch_hn_day(day, max_n)
        if stories: all_days[date_str] = _enrich(stories)
    set_news_cache("hn", all_days)
    return all_days

TLDR_FEEDS = {
    "ai":      "https://bullrich.dev/tldr-rss/ai.rss",
    "dev":     "https://bullrich.dev/tldr-rss/tech.rss",
    "security":"https://bullrich.dev/tldr-rss/devops.rss",
    "design":  "https://bullrich.dev/tldr-rss/design.rss",
    "startup": "https://bullrich.dev/tldr-rss/founders.rss",
}

def fetch_tldr():
    cached = get_news_cache("tldr")
    if cached: return cached
    articles, seen = [], set()
    for section, feed_url in TLDR_FEEDS.items():
        try:
            res = requests.get(feed_url, headers=HEADERS, timeout=12)
            if res.status_code != 200: continue
            soup = BeautifulSoup(res.content, "xml")
            count = 0
            for item in soup.find_all("item"):
                t = item.find("title"); d = item.find("description"); pub = item.find("pubDate")
                title = re.sub(r'\s*\(\d+\s+minute\s+read\)','', t.get_text(strip=True) if t else "").strip()
                desc  = re.sub(r'<[^>]+>','', d.get_text(strip=True) if d else "")[:200]
                url = ""
                lk = item.find("link")
                if lk: url = lk.get_text(strip=True)
                if not url:
                    gd = item.find("guid")
                    if gd: url = gd.get_text(strip=True)
                pub_date = ""
                try:
                    pt = pub.get_text(strip=True) if pub else ""
                    pub_date = parsedate_to_datetime(pt).strftime("%Y-%m-%d") if pt else ""
                except: pass
                if not title or title in seen: continue
                seen.add(title)
                articles.append({"title":title,"url":url,"summary":desc,
                    "date":pub_date,"section":section,"source":"tldr"})
                count += 1
                if count >= 6: break
        except: continue
    result = _enrich(articles)
    set_news_cache("tldr", result)
    return result

def guess_travel_cat(title, summary):
    t = (title+" "+summary).lower()
    if any(k in t for k in ["airline","flight","aviation","airport","airways"]): return "airline"
    if any(k in t for k in ["hotel","hospitality","accommodation","hilton","marriott","hyatt"]): return "hotel"
    if any(k in t for k in ["booking.com","expedia","airbnb","tripadvisor","ota"]): return "ota"
    if any(k in t for k in ["startup","funding","raises","seed","series a","series b","venture"]): return "startup"
    if any(k in t for k in ["ai","artificial intelligence","llm","generative","chatgpt"]): return "ai"
    if any(k in t for k in ["payment","fintech","wallet","currency"]): return "payment"
    return "other"

def fetch_skift():
    cached = get_news_cache("skift")
    if cached: return cached
    try:
        res = requests.get("https://skift.com/feed/", headers=HEADERS, timeout=12)
        res.raise_for_status()
        soup = BeautifulSoup(res.content, "xml")
        articles = []
        for item in soup.find_all("item"):
            t = item.find("title"); lk = item.find("link")
            d = item.find("description"); pub = item.find("pubDate")
            title = t.get_text(strip=True) if t else ""
            link  = lk.get_text(strip=True) if lk else ""
            desc  = re.sub(r'<[^>]+>','', d.get_text(strip=True) if d else "")[:300]
            pub_date = ""
            try:
                pt = pub.get_text(strip=True) if pub else ""
                pub_date = parsedate_to_datetime(pt).strftime("%Y-%m-%d") if pt else ""
            except: pass
            if not title or not link: continue
            articles.append({"title":title,"url":link,"summary":desc,
                "date":pub_date,"section":guess_travel_cat(title,desc),"source":"skift"})
        result = _enrich(articles)
        set_news_cache("skift", result)
        return result
    except: return []

# ══════════════════════════════════════════════════════════
# TechCrunch fetcher
# ══════════════════════════════════════════════════════════
TC_FEEDS = {
    "latest":    ("https://techcrunch.com/feed/",                                          "latest",         10),
    "ai":        ("https://techcrunch.com/category/artificial-intelligence/feed/",         "ai",             10),
    "startups":  ("https://techcrunch.com/category/startups/feed/",                        "startup",        10),
    "security":  ("https://techcrunch.com/category/security/feed/",                        "security",       20),
    "venture":   ("https://techcrunch.com/category/venture/feed/",                         "venture",        20),
    "apps":      ("https://techcrunch.com/category/apps/feed/",                            "apps",           20),
    "transport": ("https://techcrunch.com/category/transportation/feed/",                  "transportation", 20),
}

def _parse_tc_feed(feed_url: str, section: str, max_n: int):
    res = requests.get(feed_url, headers=HEADERS, timeout=12)
    res.raise_for_status()
    soup = BeautifulSoup(res.content, "xml")
    articles = []
    for item in soup.find_all("item")[:max_n]:
        t   = item.find("title")
        lk  = item.find("link")
        d   = item.find("description")
        pub = item.find("pubDate")
        cat_tag = item.find("category")
        title = t.get_text(strip=True) if t else ""
        link  = lk.get_text(strip=True) if lk else ""
        desc  = re.sub(r'<[^>]+>', '', d.get_text(strip=True) if d else "")[:300].strip()
        pub_date = ""
        try:
            pt = pub.get_text(strip=True) if pub else ""
            pub_date = parsedate_to_datetime(pt).strftime("%Y-%m-%d") if pt else ""
        except: pass
        by_tag = item.find("dc:creator")
        author = by_tag.get_text(strip=True) if by_tag else ""
        if not title or not link: continue
        articles.append({
            "title":   title,
            "url":     link,
            "summary": desc,
            "date":    pub_date,
            "by":      author,
            "section": section,
            "source":  "tc",
        })
    return articles

def fetch_techcrunch():
    cached = get_news_cache("tc")
    if cached: return cached
    result = {}
    seen = set()
    for key, (feed_url, section, max_n) in TC_FEEDS.items():
        try:
            articles = _parse_tc_feed(feed_url, section, max_n)
            deduped = []
            for a in articles:
                if a["url"] not in seen:
                    seen.add(a["url"])
                    deduped.append(a)
            result[key] = _enrich(deduped)
        except Exception:
            result[key] = []
    set_news_cache("tc", result)
    return result

# ══════════════════════════════════════════════════════════
# API Routes
# ══════════════════════════════════════════════════════════
@app.get("/api/hn")
def get_hn():
    try: return fetch_hn_week()
    except Exception as e: raise HTTPException(503, f"抓取失败：{e}")

@app.get("/api/tldr")
def get_tldr():
    try: return fetch_tldr()
    except Exception as e: raise HTTPException(503, f"抓取失败：{e}")

@app.get("/api/skift")
def get_skift():
    try: return fetch_skift()
    except Exception as e: raise HTTPException(503, f"抓取失败：{e}")

@app.get("/api/tc")
def get_tc():
    try: return fetch_techcrunch()
    except Exception as e: raise HTTPException(503, f"抓取失败：{e}")

@app.get("/api/cache/status")
def cache_status():
    """返回各数据源缓存状态和更新时间"""
    with _news_lock:
        status = {}
        for key in ["hn","tldr","skift","tc"]:
            entry = _news_cache.get(key)
            if entry:
                age = int(time.time() - entry["ts"])
                status[key] = {
                    "cached": True,
                    "age_seconds": age,
                    "next_refresh_seconds": max(0, 3600 - age),
                    "updated_at": datetime.fromtimestamp(entry["ts"]).strftime("%H:%M")
                }
            else:
                status[key] = {"cached": False}
    return status

class ExplainRequest(BaseModel):
    title: str; url: str; summary: str = ""

@app.post("/api/explain")
def explain(req: ExplainRequest):
    api_key = os.environ.get("ANTHROPIC_API_KEY","")
    if not api_key: raise HTTPException(500, "服务器未配置 API Key")
    try:
        cached = get_ai_cache(req.title, req.url)
        if cached:
            return {"title_zh":cached[0],"explain":cached[1],"implications":cached[2],"category":cached[3]}
        t, e, i, c = explain_story(req.title, req.url, api_key, req.summary)
        return {"title_zh":t,"explain":e,"implications":i,"category":c}
    except Exception as ex:
        raise HTTPException(503, f"AI 解读失败，请稍后重试：{ex}")

class ReadRequest(BaseModel):
    url: str

@app.post("/api/read")
def deep_read(req: ReadRequest):
    api_key = os.environ.get("ANTHROPIC_API_KEY","")
    if not api_key: raise HTTPException(500, "服务器未配置 API Key")
    try:
        res = requests.get(req.url, headers=HEADERS, timeout=15)
        res.raise_for_status()
        soup = BeautifulSoup(res.text, "html.parser")
        article = soup.find("article")
        paragraphs = article.find_all("p") if article else soup.find_all("p")
        text = "\n".join(p.get_text(strip=True) for p in paragraphs if len(p.get_text(strip=True)) > 40)
        page_title_tag = soup.find("title")
        page_title = page_title_tag.get_text(strip=True) if page_title_tag else req.url
        content = text[:6000] or "（未能提取到正文）"
    except Exception as e:
        raise HTTPException(400, f"无法抓取该页面：{e}")

    try:
        client = anthropic.Anthropic(api_key=api_key)
        msg = client.messages.create(
            model="claude-haiku-4-5-20251001", max_tokens=1200,
            messages=[{"role":"user","content":f"""你是科技内容解说专家，用通俗中文深度解析以下文章。

标题：{page_title}
内容：{content}

严格按以下格式输出：

[TITLE]
一句话（15字以内）概括核心

[WHAT]
这篇文章在讲什么？3-4句，像朋友聊天，专业词用生活比喻解释。

[WHY]
为什么重要？2-3句。

[IMPACT]
对普通人有何实际影响？3-4句，要具体。

[CONCEPTS]
最难理解的3个概念，每行一个：
概念名称：生活比喻解释（不超过30字）"""}])

        raw = msg.content[0].text
        def ex(tag, nexts):
            if f"[{tag}]" not in raw: return ""
            part = raw.split(f"[{tag}]")[1]
            for nt in nexts:
                if f"[{nt}]" in part: part = part.split(f"[{nt}]")[0]
            return part.strip()

        return {
            "page_title": page_title,
            "title_zh":   ex("TITLE",   ["WHAT","WHY","IMPACT","CONCEPTS"]),
            "what":       ex("WHAT",    ["WHY","IMPACT","CONCEPTS"]),
            "why":        ex("WHY",     ["IMPACT","CONCEPTS"]),
            "impact":     ex("IMPACT",  ["CONCEPTS"]),
            "concepts":   ex("CONCEPTS",["XXXXXX"]),
            "source_url": req.url,
        }
    except Exception as e:
        raise HTTPException(503, f"AI 分析失败，请稍后重试：{e}")
