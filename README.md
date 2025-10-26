Telegram Media Downloader Bot

A Python Telegram bot that downloads media from allowed channels (where the bot is explicitly added) and saves files to a configurable local folder on your laptop.

Features
- Only processes channels the bot is added to and explicitly allowed via config
- Supports photos, videos, documents, audio, voice, video notes, and animations (GIFs)
- Media groups (albums) are saved cohesively in a common subfolder
- Deterministic filenames with a configurable template, no overwrites by default
- Cross-platform paths (Windows/macOS/Linux)
- Graceful shutdown and basic retry logic

Tech stack
- Python 3.10+
- python-telegram-bot v20+
- python-dotenv

Repository structure
- requirements.txt
- .env.example
- src/bot/main.py (entry point; app setup, handlers wiring, run loop)
- src/bot/config.py (loads env/config; validates paths and channel IDs)
- src/bot/handlers.py (message handlers; media download logic; media-group handling)

Prerequisites and BotFather setup
1) Create a bot via @BotFather and obtain a bot token (TG_BOT_TOKEN)
2) Add the bot to your channel(s) as an admin so it can receive channel posts
3) Obtain the numeric channel ID:
   - Temporarily forward a post from the channel to your bot or a test chat and inspect the update, or
   - Use a helper bot like @getidsbot, or
   - If you know the channel username, many admin tools can reveal the numeric ID
   Note: Channel IDs typically start with -100, e.g., -1001234567890

Configuration
Copy .env.example to .env and fill in values:
- TG_BOT_TOKEN: Bot token from @BotFather
- DOWNLOAD_DIR: Path for saving files (e.g., ./downloads). The directory will be created if needed.
- ALLOWED_CHANNEL_IDS: Comma-separated numeric chat IDs (e.g., -1001234567890,-100987654321)
- FILENAME_TEMPLATE (optional): Default "{date}_{chat}_{msgid}_{name}"
- SAVE_BY_CHAT_SUBDIR (optional, default true): Save files grouped by chat as downloads/<chat>/...
- HANDLE_STICKERS (optional, default false): Save stickers (webp/tgs/webm)
- SKIP_DUPLICATES (optional, default true): Skip media the bot has already seen during the current run
- MEDIA_GROUP_DEBOUNCE_SECS (optional, default 1.2): Debounce window for grouping album messages

Setup
1) Create and activate a virtual environment
   - macOS/Linux:
     python3 -m venv .venv
     source .venv/bin/activate
   - Windows (PowerShell):
     py -3 -m venv .venv
     .\.venv\Scripts\Activate.ps1
2) Install dependencies
   pip install -r requirements.txt
3) Create configuration
   cp .env.example .env
   # Edit .env and set your values

Running locally
- Run the bot with:
  python -m src.bot.main

How it works
- The bot only processes channel posts where the bot is a member (ideally admin) and the channel ID is listed in ALLOWED_CHANNEL_IDS
- On each incoming channel post, the bot:
  1) Verifies chat.id is allowed
  2) Detects and downloads supported media types
  3) Builds a destination filename using the template and stores to DOWNLOAD_DIR (optionally under per-chat subdir)
  4) For media groups (albums), the bot groups items using a short debounce and saves them into a common subfolder: downloads/<chat>/<date>_<groupid>/...

Supported media types
- Photos (highest resolution)
- Videos
- Documents (any file)
- Audio
- Voice
- Video notes
- Animations (GIF)
- Stickers (optional, off by default)

Notes
- Telegram bot API has file size limits. Very large media may not be retrievable by bots.
- The bot does not attempt to access channels it is not part of and will ignore posts from non-allowed channels.

Troubleshooting
- Ensure the bot is added to the channel as an admin
- Double-check ALLOWED_CHANNEL_IDS includes the numeric ID of your channel
- Run with increased logging by setting the environment variable:
  LOG_LEVEL=DEBUG python -m src.bot.main

Security and compliance
- The bot processes only channels it is added to and that are explicitly configured in ALLOWED_CHANNEL_IDS.
- No user-account scraping or bypassing Telegram restrictions.

License
This project is provided as-is for personal use.
