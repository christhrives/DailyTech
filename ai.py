import anthropic
import time
from .cache import get_ai_cache, set_ai_cache

VALID_CATEGORIES = {"ai","startup","security","dev","science","design","other"}

def guess_category(title: str) -> str:
    t = title.lower()
    if any(k in t for k in ["ai","llm","gpt","claude","gemini","openai","neural"]): return "ai"
    if any(k in t for k in ["startup","funding","ipo","raise","billion","valuation"]): return "startup"
    if any(k in t for k in ["hack","security","vuln","breach","exploit","malware"]): return "security"
    if any(k in t for k in ["rust","python","javascript","linux","open source","github"]): return "dev"
    if any(k in t for k in ["science","physics","biology","climate","space","nasa"]): return "science"
    if any(k in t for k in ["design","ux","ui","branding","figma"]): return "design"
    return "other"

def explain_story(title: str, url: str, api_key: str, existing_summary: str = ""):
    cached = get_ai_cache(title, url)
    if cached:
        return cached[0], cached[1], cached[2], cached[3]

    client = anthropic.Anthropic(api_key=api_key, timeout=40.0)
    summary_hint = f"\n已有摘要（英文）：{existing_summary}" if existing_summary else ""
    prompt = f"""你是科技新闻解说员，解读以下新闻。

标题：{title}{summary_hint}
{('链接：' + url) if url else ''}

严格按以下格式输出，保留所有标记：

[TITLE]
翻译成简洁中文标题（10字以内，无引号）

[CATEGORY]
从以下选一个最合适的分类（只输出英文key）：ai / startup / security / dev / science / design / other

[EXPLAIN]
2-3句通俗解释：是什么，为何受关注。语言像朋友聊天。

[IMPLICATIONS]
2-3句：对不懂技术的普通人有何实际影响？"""

    for attempt in range(3):
        try:
            msg = client.messages.create(
                model="claude-haiku-4-5-20251001",
                max_tokens=600,
                messages=[{"role": "user", "content": prompt}]
            )
            text = msg.content[0].text

            def extract(tag, next_tags):
                if f"[{tag}]" not in text: return ""
                part = text.split(f"[{tag}]")[1]
                for nt in next_tags:
                    if f"[{nt}]" in part: part = part.split(f"[{nt}]")[0]
                return part.strip().split("\n")[0].strip() if tag in ["TITLE","CATEGORY"] else part.strip()

            title_zh     = extract("TITLE",       ["CATEGORY","EXPLAIN","IMPLICATIONS"]) or title
            category     = extract("CATEGORY",    ["EXPLAIN","IMPLICATIONS"]).lower().strip()
            explain      = extract("EXPLAIN",     ["IMPLICATIONS"])
            implications = extract("IMPLICATIONS",["XXXXXX"])
            if category not in VALID_CATEGORIES:
                category = guess_category(title)

            set_ai_cache(title, url, title_zh, explain, implications, category)
            return title_zh, explain, implications, category

        except Exception as e:
            if attempt < 2:
                time.sleep(2 ** attempt)
            else:
                raise e
