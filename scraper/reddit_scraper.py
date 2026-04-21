"""Reddit scraper — fetches posts matching pain-point keywords from target subreddits into a local SQLite database."""

import logging
import os
import random
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path

import praw
import prawcore
from dotenv import load_dotenv

SUBREDDITS = [
    "SaaS",
    "Entrepreneur",
    "smallbusiness",
    "webdev",
    "freelance",
    "Shopify",
    "marketing",
    "startups",
    "sideproject",
]

KEYWORDS = [
    "i wish",
    "is there a tool",
    "how do i",
    "anyone else struggle",
    "looking for",
    "alternative to",
    "i'd pay",
    "wish there was",
    "does anyone know a tool",
    "we need a tool",
]

MIN_SCORE = 5
MIN_CONTENT_LEN = 50
POSTS_PER_SUBREDDIT = 100
REQUEST_DELAY_SECONDS = 2.0
MAX_RETRIES = 5

DEFAULT_DB_PATH = "./data/pain_scanner.db"

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS sources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    type TEXT NOT NULL,
    last_scraped_at TEXT
);

CREATE TABLE IF NOT EXISTS raw_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id INTEGER REFERENCES sources(id),
    external_id TEXT,
    title TEXT,
    content TEXT,
    author TEXT,
    url TEXT,
    score INTEGER,
    created_at TEXT,
    scraped_at TEXT DEFAULT CURRENT_TIMESTAMP,
    processed INTEGER DEFAULT 0,
    UNIQUE(source_id, external_id)
);

CREATE INDEX IF NOT EXISTS raw_items_processed_idx ON raw_items(processed);
"""

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(message)s",
    level=logging.INFO,
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger("reddit_scraper")


def contains_keyword(text: str) -> bool:
    if not text:
        return False
    lower = text.lower()
    return any(kw in lower for kw in KEYWORDS)


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA_SQL)
    conn.commit()


def upsert_source(conn: sqlite3.Connection, name: str, type_: str) -> int:
    row = conn.execute("SELECT id FROM sources WHERE name = ?", (name,)).fetchone()
    if row:
        return row[0]
    cur = conn.execute(
        "INSERT INTO sources (name, type) VALUES (?, ?)",
        (name, type_),
    )
    conn.commit()
    return cur.lastrowid


def mark_source_scraped(conn: sqlite3.Connection, source_id: int) -> None:
    conn.execute(
        "UPDATE sources SET last_scraped_at = ? WHERE id = ?",
        (datetime.now(timezone.utc).isoformat(), source_id),
    )
    conn.commit()


def existing_external_ids(
    conn: sqlite3.Connection, source_id: int, external_ids: list[str]
) -> set[str]:
    if not external_ids:
        return set()
    placeholders = ",".join("?" * len(external_ids))
    cur = conn.execute(
        f"SELECT external_id FROM raw_items WHERE source_id = ? AND external_id IN ({placeholders})",
        [source_id, *external_ids],
    )
    return {row[0] for row in cur.fetchall()}


def fetch_subreddit_with_retry(reddit: praw.Reddit, name: str) -> list:
    delay = 1.0
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            return list(reddit.subreddit(name).new(limit=POSTS_PER_SUBREDDIT))
        except prawcore.exceptions.PrawcoreException as e:
            log.warning(
                "r/%s fetch attempt %d/%d failed: %s",
                name,
                attempt,
                MAX_RETRIES,
                e,
            )
            if attempt == MAX_RETRIES:
                raise
            time.sleep(delay + random.uniform(0, 0.5))
            delay = min(delay * 2, 60)
    return []


def scrape_subreddit(reddit: praw.Reddit, conn: sqlite3.Connection, name: str) -> int:
    source_name = f"reddit:r/{name}"
    source_id = upsert_source(conn, source_name, "reddit")
    log.info("Scraping r/%s (source_id=%d)", name, source_id)

    posts = fetch_subreddit_with_retry(reddit, name)
    candidates = []
    for p in posts:
        content = p.selftext or ""
        if p.score < MIN_SCORE:
            continue
        if len(content) < MIN_CONTENT_LEN:
            continue
        if not (contains_keyword(p.title) or contains_keyword(content)):
            continue
        candidates.append(p)

    if not candidates:
        log.info("r/%s: 0 posts pass filter", name)
        mark_source_scraped(conn, source_id)
        return 0

    ids_to_check = [p.id for p in candidates]
    existing = existing_external_ids(conn, source_id, ids_to_check)
    new_posts = [p for p in candidates if p.id not in existing]

    if not new_posts:
        log.info("r/%s: all %d candidates already in DB", name, len(candidates))
        mark_source_scraped(conn, source_id)
        return 0

    rows = [
        {
            "source_id": source_id,
            "external_id": p.id,
            "title": p.title,
            "content": p.selftext or "",
            "author": str(p.author) if p.author else None,
            "url": f"https://reddit.com{p.permalink}",
            "score": p.score,
            "created_at": datetime.fromtimestamp(p.created_utc, timezone.utc).isoformat(),
            "processed": 0,
        }
        for p in new_posts
    ]

    conn.executemany(
        """INSERT INTO raw_items
           (source_id, external_id, title, content, author, url, score, created_at, processed)
           VALUES (:source_id, :external_id, :title, :content, :author, :url, :score, :created_at, :processed)""",
        rows,
    )
    conn.commit()
    log.info(
        "r/%s: inserted %d new posts (filtered from %d candidates)",
        name,
        len(rows),
        len(candidates),
    )
    mark_source_scraped(conn, source_id)
    return len(rows)


def main() -> None:
    load_dotenv()

    reddit_client_id = os.getenv("REDDIT_CLIENT_ID")
    reddit_client_secret = os.getenv("REDDIT_CLIENT_SECRET")
    reddit_user_agent = os.getenv("REDDIT_USER_AGENT", "reddit-pain-scanner/1.0")

    missing = [
        k
        for k, v in {
            "REDDIT_CLIENT_ID": reddit_client_id,
            "REDDIT_CLIENT_SECRET": reddit_client_secret,
        }.items()
        if not v
    ]
    if missing:
        raise RuntimeError(f"Missing required env vars: {', '.join(missing)}")

    db_path = Path(os.getenv("SQLITE_DB_PATH", DEFAULT_DB_PATH))
    db_path.parent.mkdir(parents=True, exist_ok=True)

    reddit = praw.Reddit(
        client_id=reddit_client_id,
        client_secret=reddit_client_secret,
        user_agent=reddit_user_agent,
    )
    reddit.read_only = True

    conn = sqlite3.connect(db_path)
    try:
        init_db(conn)

        total = 0
        for name in SUBREDDITS:
            try:
                total += scrape_subreddit(reddit, conn, name)
            except Exception as e:
                log.error("r/%s scrape failed: %s", name, e)
            time.sleep(REQUEST_DELAY_SECONDS)

        log.info(
            "Done. Inserted %d new posts total across %d subreddits.",
            total,
            len(SUBREDDITS),
        )
    finally:
        conn.close()


if __name__ == "__main__":
    main()
