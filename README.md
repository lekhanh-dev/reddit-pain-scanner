# reddit-pain-scanner

A personal, single-user research tool that monitors a small set of public
entrepreneurship and developer subreddits for posts expressing unmet
needs ("I wish there was a tool that...", "looking for an alternative
to..."). Excerpts and links to the original posts are stored in a
local SQLite file on my own machine for offline reading.

This is not a SaaS, a service, or a public product. It is a personal
research helper, used by a single person (me) to keep up with
discussions in communities I am already a member of.

## What it does

- Read-only access to Reddit's public API via PRAW.
- Fetches up to 100 newest posts per day from ~9 public subreddits
  (listed below).
- Filters results locally by keyword phrases and minimum post score.
- Stores title, short excerpt, author username, score, and a direct URL
  back to the original Reddit post.
- Runs manually, or via a cron job on my own local machine. No cloud
  deployment, no always-on service.

## What it does NOT do

- Does not post, comment, vote, subscribe, message, or otherwise write
  to Reddit.
- Does not scrape user profiles or track individual Redditors.
- Does not attempt to re-identify anyone, infer sensitive traits, or
  match Reddit data against off-platform identifiers.
- Does not train or fine-tune any machine learning model. No model
  training, no datasets are assembled for model development.
- Does not redistribute, republish, or resell Reddit content. All data
  is stored in a local SQLite file on my personal machine. Nothing is
  uploaded to any cloud database, shared with third parties, or shown
  to anyone else.
- Does not bulk-scrape historical posts. Only the `new()` listing is
  read.

## Where data is stored

All scraped content is stored in a single SQLite file on my personal
machine (default path: `./data/pain_scanner.db`). The file is not
synced to any cloud service, not uploaded to any remote storage, and
not shared with anyone.

## Rate limits

The scraper enforces a 2-second delay between requests. Peak request
rate is under 30 requests/minute, well below Reddit's 100 req/min
limit. No aggressive polling or burst behavior.

## Subreddits accessed

Only these public subreddits:

- r/SaaS
- r/Entrepreneur
- r/smallbusiness
- r/webdev
- r/freelance
- r/Shopify
- r/marketing
- r/startups
- r/sideproject

## Attribution

Every stored excerpt retains a direct link back to the original Reddit
post. No content is republished or displayed outside my personal
environment. If a post is deleted on Reddit, I do not retain a public
copy.

## Setup

Requires a Reddit "script" app registered under my own Reddit account.

```bash
pip install -r requirements.txt
cp .env.example .env    # fill in credentials
python scraper/reddit_scraper.py
```

The scraper creates the SQLite file automatically on first run.

### Required environment variables

- `REDDIT_CLIENT_ID`
- `REDDIT_CLIENT_SECRET`
- `REDDIT_USER_AGENT`

Optional:

- `SQLITE_DB_PATH` — path to the local SQLite file (default: `./data/pain_scanner.db`)

Credentials and the SQLite file are never committed to the repository.

## Compliance

This tool is intended to operate within:

- Reddit's Data API Terms and Responsible Builder Policy.
- Reddit's rate limits (100 req/min).
- The prohibition on using Reddit data to train ML/AI models.
- The prohibition on re-identification and privacy violations.
- The prohibition on sharing or commercializing Reddit data — data is
  stored only in a local SQLite file and is never transmitted to any
  third party or cloud service.

If access is revoked or policies change, the tool will stop accessing
the Reddit API.
