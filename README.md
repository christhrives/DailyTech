# 科技日报 (每日中文科技资讯) — Daily Tech Intelligence

#### Video Demo: <https://drive.google.com/file/d/1GJqUlKynFyLVetePOTLotugMNfsB8Csa/view?usp=sharing>

#### Description:

## Overview

科技日报 (Daily Tech Intelligence Chinese Interpreter) is a full-stack web application that aggregates daily technology news from four major sources — Hacker News, TLDR Newsletter, TechCrunch, and Skift (travel tech) — and uses Claude AI to translate, summarize, and explain each article in plain, accessible Chinese. The goal is to help Chinese-speaking readers who are not deeply technical stay informed about the fast-moving world of technology without needing to read dense English content or understand industry jargon.

The application is built with a FastAPI Python backend and a pure HTML/CSS/JavaScript frontend styled after the editorial aesthetic of The New York Times — with Playfair Display serif typography, a warm cream color palette, and deliberate typographic hierarchy. Every design decision was made to feel like reading a premium publication, not a generic dashboard.

## Motivation

As someone learning to code through CS50 and navigating the tech industry from a non-engineering background, I found it difficult to follow fast-moving tech news. Most aggregators are in English, full of jargon, and offer no explanation of why a story matters. I wanted to build a tool I would actually use every day — one that not only translates headlines but genuinely explains what each story means for ordinary people.

## Features

- **Multi-source aggregation** — Hacker News (via Algolia API), TLDR Newsletter (via RSS), TechCrunch (via RSS across 7 categories), and Skift travel tech news (via RSS feed)
- **AI-powered Chinese explainers** — Each article gets a translated Chinese title, a plain-language summary, and an "Implications" section explaining real-world impact for non-technical readers
- **Deep Read panel** — Paste any URL and get a full AI analysis: what it is, why it matters, how it affects ordinary people, and a glossary of key concepts. Analyzed articles are automatically saved to favorites
- **Favorites** — Save articles with full AI content to browser localStorage; persists across server restarts without requiring a database or user account
- **Read tracking** — Articles you have opened are marked as read and visually dimmed, stored in localStorage
- **One-click sharing** — Copy a formatted Chinese summary (title, explanation, implications, source URL) to clipboard, ready to paste into WeChat or any messaging app
- **Search** — Filter articles across all tabs by keyword in real time
- **Live cache status** — Masthead displays last update time and next refresh countdown for each data source
- **Server-side caching** — News data is cached in memory for one hour, preventing redundant API calls and speeding up page loads
- **SQLite AI cache** — AI-generated content is stored permanently in a local SQLite database; the same article is never processed twice, keeping API costs minimal
- **NYT Editorial design** — Playfair Display italic masthead, Source Serif body text, DM Mono for labels and metadata, warm cream backgrounds, gold accent colors

## File Structure

**`main.py`** — The core FastAPI application. Contains all backend logic in a single file: news fetching from HN, TLDR, TechCrunch (7 sections: latest, AI, startups, security, venture, apps, transportation), and Skift; in-memory TTL caching for news data; SQLite caching for AI results; Claude API calls with exponential backoff retry logic; the deep read endpoint; and all REST API routes (`/api/hn`, `/api/tldr`, `/api/skift`, `/api/tc`, `/api/explain`, `/api/read`, `/api/cache/status`).

**`frontend/index.html`** — The single-page HTML shell. Defines the masthead with live cache status, navigation tabs for all five sources, main content area, sidebar with search and favorites preview, and the deep read overlay panel.

**`frontend/css/style.css`** — All styling for the application. Implements the full NYT-inspired editorial design system using CSS custom properties for colors, fonts, and spacing. Includes responsive breakpoints for mobile.

**`frontend/js/app.js`** — All frontend JavaScript. Handles tab switching, news rendering for all sources, article expand/collapse with AI explain requests, favorites (localStorage), read tracking (localStorage), search filtering across all tabs, the share function, deep read panel, and live cache status updates. No frameworks — pure vanilla JavaScript (~700 lines).

**`run.py`** — Simple entry point that launches the uvicorn ASGI server.

**`requirements.txt`** — Python dependencies: FastAPI, uvicorn, anthropic, requests, beautifulsoup4, lxml, python-multipart.

**`render.yaml`** — Deployment configuration for Render.com free hosting.

## Design Decisions

**Single-file backend vs. modular structure** — I initially split the backend into separate modules (`fetchers.py`, `ai.py`, `cache.py`, `favorites.py`) following standard software engineering practices. However, a single `main.py` proved significantly easier to manage and debug for a project of this scale. The trade-off between modularity and simplicity was deliberate.

**localStorage for favorites and read state** — Rather than storing user data in a server-side database, I chose browser localStorage. This means data persists across server restarts — important for free hosting platforms that restart frequently — and requires no user authentication. The trade-off is that favorites do not sync across devices, which is acceptable for a personal daily reading tool.

**Claude Haiku over Opus** — Early versions used Claude Opus for article explanations, which cost approximately $0.57 per full news load. Switching to Claude Haiku reduced this to under $0.03 while maintaining quality sufficient for news summarization — a 95% cost reduction with minimal quality loss.

**RSS over scraping for TechCrunch** — TechCrunch provides official RSS feeds for each category (`/category/artificial-intelligence/feed/`, `/category/startups/feed/`, etc.), making it far more reliable than HTML scraping. This approach also respects the publisher's intent and avoids issues with JavaScript-rendered content or anti-bot measures.

**Vanilla JS over React/Vue** — Given this is my first full web application, I deliberately avoided JavaScript frameworks to ensure I understood every line of code. The result is approximately 700 lines of well-commented vanilla JavaScript that handles all state, rendering, and API communication without any build tooling.

**NYT Editorial aesthetic** — Most AI tools look the same: white backgrounds, generic fonts, purple gradients. I wanted this tool to feel like a premium publication worth opening every morning, which led to the Playfair Display and Source Serif typographic system and the warm cream color palette inspired by print journalism.

## Technical Stack

- **Backend**: Python 3.9, FastAPI, uvicorn
- **AI**: Anthropic Claude Haiku (claude-haiku-4-5-20251001)
- **Data sources**: Algolia HN Search API, bullrich.dev TLDR RSS, TechCrunch RSS (7 categories), Skift RSS
- **Storage**: SQLite (AI cache), browser localStorage (favorites, read state), in-memory dict (news cache)
- **Frontend**: HTML5, CSS3, Vanilla JavaScript (ES6+)
- **Fonts**: Playfair Display, Source Serif 4, DM Sans, DM Mono (Google Fonts)
- **Deployment**: Render.com (free tier)
