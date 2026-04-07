import json
import os
from datetime import datetime

FAVS_FILE = os.path.join(os.path.dirname(__file__), "..", "favorites.json")

def load_favorites():
    if os.path.exists(FAVS_FILE):
        try:
            with open(FAVS_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return []
    return []

def save_favorites(favs):
    with open(FAVS_FILE, "w", encoding="utf-8") as f:
        json.dump(favs, f, ensure_ascii=False, indent=2)

def toggle_favorite(item: dict):
    favs = load_favorites()
    key = item.get("url") or item.get("title")
    existing = [f for f in favs if (f.get("url") or f.get("title")) == key]
    if existing:
        favs = [f for f in favs if (f.get("url") or f.get("title")) != key]
    else:
        favs.append({**item, "saved_at": datetime.now().strftime("%Y-%m-%d %H:%M")})
    save_favorites(favs)
