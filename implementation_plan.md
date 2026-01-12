# Implementation Plan - Telegram Channel Archiver

## Goal
Implement a Telegram Channel Text Archiver feature that scrapes channel history (text only), generates a JSON/HTML export, and delivers it as a ZIP file. The system must support account rotation (Userbots) to handle rate limits.

## User Review Required
> [!IMPORTANT]
> **Database Decision**: The spec requested SQLite. However, the project is already fully integrated with **PostgreSQL** and **Redis**. 
> **Decision**: I will use the existing **PostgreSQL** for task tracking and **Redis** for queueing to maintain architectural consistency and avoid adding a secondary database (SQLite).

> [!WARNING]
> **Dependencies**: Adding `jinja2` for templating.

## Proposed Changes

### 1. Dependencies and Configuration
- **File**: `requirements.txt`
  - Add `jinja2`.
- **File**: `common/settings.py`
  - Add `tg_sessions`: List[str] (parsed from `SESSION_1`, `SESSION_2`, etc. or a JSON string).

### 2. Core Worker Logic (`services/worker_tg_scraper`)

#### [MODIFY] `client.py` (Major Refactor)
- Rename `TelegramClientManager` to `SessionManager`.
- Implement `Round-Robin` rotation logic.
- Implement `FloodWait` handling:
  - Mark session as "COOLDOWN".
  - Automatically switch to next available session.
- Load sessions from environment variables matching `TG_SESSION_*`.

#### [NEW] `dumper.py`
- Class `ChannelDumper`.
- Logic:
  - `get_chat_history` iteration.
  - Filter out media downloads (only log metadata).
  - Collect messages into simplified JSON structure.

#### [NEW] `generator.py`
- HTML generation using `jinja2`.
- Function `generate_archive(messages: List[dict], output_dir: Path) -> Path`.
- Will create `data.json`, `index.html`.

#### [NEW] `templates/index.html` (Jinja2 Template)
- Clean, modern, "Tailwind-like" chat interface.
- Local CSS (no CDN dependencies typically preferred for offline viewers, or inline styles).

#### [MODIFY] `__main__.py`
- Add handler for new task type `ChannelArchiveTask`.
- Integrate `SessionManager`, `ChannelDumper`, and `generator`.
- Zip the resulting folder and send to user.

### 3. Shared Schemas (`common/schemas.py`)
- Add `ChannelArchiveTask` Pydantic model.

### 4. Bot Interface (`services/bot_downloader`)
- **File**: `handlers.py`
  - Detect archive request (e.g., via a specific command or menu option, user said "/start [Link]" typically triggers default flow, but maybe we need a mode switch).
  - *Assumption*: For now, I will add a `/archive <link>` command to distinct it from media downloader.

## Verification Plan

### Automated Tests
- **Script**: `tests/test_archiver.py` (New)
  - Unit test `SessionManager` rotation (mocked).
  - Unit test `ChannelDumper` formatting.
  - Unit test `generator` HTML output.

### Manual Verification
1.  **Configure `.env`**: Add dummy/real session strings.
2.  **Run Worker**: `python -m services.worker_tg_scraper`.
3.  **Run Bot**: `python -m services.bot_downloader`.
4.  **Send Command**: `/archive @durov`.
5.  **Check Output**:
    - Receive ZIP file.
    - Extract and open `index.html`.
    - Verify text content and "Image not downloaded" placeholders.
