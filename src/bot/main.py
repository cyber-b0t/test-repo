from __future__ import annotations

import logging
import os

from telegram.ext import Application, ApplicationBuilder

from .config import Config
from .handlers import register_handlers


def setup_logging() -> None:
    level = os.getenv("LOG_LEVEL", "INFO").upper()
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    )


def main() -> None:
    setup_logging()
    logger = logging.getLogger(__name__)

    try:
        config = Config.from_env()
    except Exception as e:
        logger.error("Failed to load configuration: %s", e)
        raise

    logger.info("Download dir: %s", config.download_dir)
    logger.info("Allowed channels: %s", ", ".join(map(str, sorted(config.allowed_channel_ids))) or "<none>")

    app: Application = ApplicationBuilder().token(config.token).build()

    register_handlers(app, config)

    # Only receive channel posts and edited posts
    allowed_updates = ["channel_post", "edited_channel_post"]

    logger.info("Bot starting... Press Ctrl+C to stop.")
    app.run_polling(allowed_updates=allowed_updates)


if __name__ == "__main__":
    main()
