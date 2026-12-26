import json
import os
import sqlite3
from pathlib import Path
from typing import Optional
import feedparser
from dotenv import load_dotenv
from google import genai
from google.genai import types

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
DB_PATH = Path(__file__).resolve().parent.parent / "geofinance.db"
load_dotenv(ROOT_DIR / ".env")

RSS_FEEDS = [
    "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=19836108",
    "https://feeds.bbci.co.uk/news/world/rss.xml",
    "https://feeds.reuters.com/reuters/businessNews",
]

ALLOWED_THEMES = ["energie", "geopolitique", "taux_macro", "meteo_offre", "autre"]
ALLOWED_IMPACTS = ["faible", "moyen", "fort"]
ALLOWED_COMMODITIES = ["BRENT", "GOLD", "NATGAS"]


def init_news_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS news_articles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            url TEXT NOT NULL UNIQUE,
            title TEXT NOT NULL,
            published TEXT,
            source TEXT,
            summary TEXT NOT NULL,
            theme TEXT NOT NULL,
            impact TEXT NOT NULL,
            commodities_json TEXT NOT NULL
        )
        """
    )
    conn.commit()


def classify_article(client: Optional[genai.Client], title: str, snippet: str) -> dict:
    fallback = {
        "summary": snippet[:240].strip() or title,
        "theme": "autre",
        "impact": "faible",
        "commodities": [],
    }
    if client is None:
        return fallback

    prompt = (
        "Tu es un analyste macro/commodities. Résume et qualifie cet article en français.\n"
        f"Titre : {title}\n"
        f"Extrait : {snippet[:600]}\n\n"
        "Réponds uniquement avec un JSON valide respectant le schéma demandé."
    )

    schema = types.Schema(
        type=types.Type.OBJECT,
        properties={
            "summary": types.Schema(type=types.Type.STRING),
            "theme": types.Schema(type=types.Type.STRING, enum=ALLOWED_THEMES),
            "impact": types.Schema(type=types.Type.STRING, enum=ALLOWED_IMPACTS),
            "commodities": types.Schema(
                type=types.Type.ARRAY,
                items=types.Schema(type=types.Type.STRING, enum=ALLOWED_COMMODITIES),
            ),
        },
        required=["summary", "theme", "impact", "commodities"],
    )

    try:
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=schema,
                temperature=0.2,
            ),
        )
        data = json.loads(response.text)
        return {
            "summary": str(data.get("summary") or fallback["summary"])[:400],
            "theme": data.get("theme") if data.get("theme") in ALLOWED_THEMES else "autre",
            "impact": data.get("impact") if data.get("impact") in ALLOWED_IMPACTS else "faible",
            "commodities": [
                c for c in (data.get("commodities") or []) if c in ALLOWED_COMMODITIES
            ],
        }
    except Exception as exc:
        print(f"[WARN] LLM fallback sur '{title[:50]}': {exc}")
        return fallback


def fetch_and_store_news(limit_per_feed: int = 8) -> None:
    api_key = os.getenv("GEMINI_API_KEY")
    client = genai.Client(api_key=api_key) if api_key else None
    if client is None:
        print("[INFO] GEMINI_API_KEY absente : mode fallback sans classification IA.")

    conn = sqlite3.connect(DB_PATH)
    init_news_table(conn)

    inserted = 0
    for feed_url in RSS_FEEDS:
        parsed = feedparser.parse(feed_url)
        source_title = parsed.feed.get("title", feed_url)

        for entry in parsed.entries[:limit_per_feed]:
            url = (entry.get("link") or "").strip()
            title = (entry.get("title") or "").strip()
            if not url or not title:
                continue

            exists = conn.execute("SELECT 1 FROM news_articles WHERE url = ?", (url,)).fetchone()
            if exists:
                continue

            snippet = (entry.get("summary") or entry.get("description") or "").strip()
            published = (entry.get("published") or entry.get("updated") or "").strip()

            analysis = classify_article(client, title, snippet)

            conn.execute(
                """
                INSERT INTO news_articles
                    (url, title, published, source, summary, theme, impact, commodities_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    url,
                    title,
                    published,
                    source_title,
                    analysis["summary"],
                    analysis["theme"],
                    analysis["impact"],
                    json.dumps(analysis["commodities"]),
                ),
            )
            inserted += 1

    conn.commit()
    conn.close()
    print(f"Terminé. Nouveaux articles enregistrés : {inserted}")


if __name__ == "__main__":
    fetch_and_store_news()
