from __future__ import annotations

import os
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Set

from dotenv import load_dotenv

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Config:
    token: str
    download_dir: Path
    allowed_channel_ids: Set[int]
    filename_template: str = "{date}_{chat}_{msgid}_{name}"
    save_by_chat_subdir: bool = True
    handle_stickers: bool = False
    skip_duplicates: bool = True
    media_group_debounce_secs: float = 1.2

    @staticmethod
    def _parse_bool(value: str | None, default: bool) -> bool:
        if value is None:
            return default
        return value.strip().lower() in {"1", "true", "yes", "on"}

    @staticmethod
    def _parse_channel_ids(value: str | None) -> Set[int]:
        if not value:
            return set()
        result: Set[int] = set()
        for part in value.split(","):
            part = part.strip()
            if not part:
                continue
            try:
                result.add(int(part))
            except ValueError:
                logger.warning("Skipping invalid channel id in ALLOWED_CHANNEL_IDS: %s", part)
        return result

    @classmethod
    def from_env(cls) -> "Config":
        load_dotenv(override=False)

        token = os.getenv("TG_BOT_TOKEN", "").strip()
        if not token:
            raise ValueError("TG_BOT_TOKEN is required")

        download_dir_raw = os.getenv("DOWNLOAD_DIR", "./downloads").strip()
        download_dir = Path(download_dir_raw).expanduser().resolve()

        allowed_channel_ids = cls._parse_channel_ids(os.getenv("ALLOWED_CHANNEL_IDS"))
        if not allowed_channel_ids:
            logger.warning(
                "ALLOWED_CHANNEL_IDS is empty. The bot will ignore all channel posts until configured."
            )

        filename_template = os.getenv("FILENAME_TEMPLATE", "{date}_{chat}_{msgid}_{name}")
        save_by_chat_subdir = cls._parse_bool(os.getenv("SAVE_BY_CHAT_SUBDIR"), True)
        handle_stickers = cls._parse_bool(os.getenv("HANDLE_STICKERS"), False)
        skip_duplicates = cls._parse_bool(os.getenv("SKIP_DUPLICATES"), True)
        try:
            media_group_debounce_secs = float(os.getenv("MEDIA_GROUP_DEBOUNCE_SECS", "1.2"))
        except ValueError:
            media_group_debounce_secs = 1.2

        # Ensure download dir exists
        try:
            download_dir.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            raise ValueError(f"Failed to create DOWNLOAD_DIR at {download_dir}: {e}")
        if not os.access(download_dir, os.W_OK):
            raise ValueError(f"DOWNLOAD_DIR is not writable: {download_dir}")

        return cls(
            token=token,
            download_dir=download_dir,
            allowed_channel_ids=allowed_channel_ids,
            filename_template=filename_template,
            save_by_chat_subdir=save_by_chat_subdir,
            handle_stickers=handle_stickers,
            skip_duplicates=skip_duplicates,
            media_group_debounce_secs=media_group_debounce_secs,
        )

    def is_allowed_channel(self, chat_id: int) -> bool:
        return chat_id in self.allowed_channel_ids
