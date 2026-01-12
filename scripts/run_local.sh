#!/bin/bash

# Kill child processes on exit
trap 'kill $(jobs -p)' EXIT

# Activate virtual environment
source venv/bin/activate

# Load .env variables
export $(grep -v '^#' .env | xargs)

# Override specific variables for local execution
export DATABASE_URL="postgresql+asyncpg://botuser:botpass@localhost:5432/tg_bots"
export REDIS_URL="redis://localhost:6379/0"
# Unset TELEGRAM_API_URL to use cloud API (avoid path mismatch with Dockerized Bot API)
unset TELEGRAM_API_URL
export TG_SESSION_NAME="tg_scraper"

echo "🚀 Starting services locally..."

# Start Bot Interface
echo "Starting bot_downloader..."
python -m services.bot_downloader &

# Start Telegram Scraper Worker
echo "Starting worker_tg_scraper..."
python -m services.worker_tg_scraper &

# Start Downloader Worker (Instagram/TikTok)
echo "Starting worker_downloader..."
python -m services.worker_downloader &

# Wait for all background processes
wait
