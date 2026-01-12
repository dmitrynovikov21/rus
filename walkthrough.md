# Channel Archiver Walkthrough

## Overview
Added a new feature to archive Telegram channel history into a standalone HTML viewer (packaged as ZIP).

## Features
- **Text-Only Archiving**: Scrapes message history, skipping large media (placeholders added).
- **HTML Viewer**: Clean, modern offline viewer for the exported data.
- **Account Rotation**: Automatically rotates between Userbot accounts to handle rate limits.
- **Queue System**: Uses Redis to manage archiving tasks asynchronously.

## Verification
Verified using `test_archiver.py` with **Real Telegram API**.

### Test Results
- **Target**: `@durov`
- **Scraped**: 5 messages
- **Output**: `export_durov_*.zip` (Contains `data.json` and `index.html`)
- **Status**: ✅ Success

## Usage

### Bot Command
Send the following command to the bot:
```
/archive https://t.me/durov
```

### Configuration (.env)
Ensure these variables are set for the worker:
```bash
TG_API_ID=...
TG_API_HASH=...
TG_SESSION_NAME=tg_scraper
# Optional: Multiple sessions
TG_SESSIONS=["session1_string", "session2_string"]
```

## Setup for Production
1. Rebuild containers to include new dependencies (`jinja2`):
   ```bash
   docker-compose build
   docker-compose up -d
   ```
2. Ensure `scripts/auth_tg.py` is run once to generate the session file.
