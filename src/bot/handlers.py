from __future__ import annotations

import asyncio
import logging
import mimetypes
import os
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from telegram import Chat, File, Message, PhotoSize, Update
from telegram.constants import ChatType
from telegram.error import NetworkError, TelegramError
from telegram.ext import (
    Application,
    CallbackContext,
    ChannelPostHandler,
    ContextTypes,
    EditedChannelPostHandler,
)

from .config import Config

logger = logging.getLogger(__name__)


@dataclass
class MediaInfo:
    file_id: str
    file_unique_id: str
    suggested_name: Optional[str]
    mime_type: Optional[str]
    kind: str  # photo, video, document, audio, voice, video_note, animation, sticker


def sanitize_for_fs(name: str) -> str:
    name = name.strip()
    if not name:
        return "untitled"
    # Replace invalid filesystem characters across Windows/macOS/Linux
    name = re.sub(r"[\\/:*?\"<>|]", "_", name)
    # Collapse whitespace
    name = re.sub(r"\s+", "_", name)
    # Strip dots/spaces from ends
    name = name.strip(" .")
    if not name:
        return "untitled"
    return name[:255]


def dt_to_str_utc(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return dt.strftime("%Y%m%d_%H%M%S")


def guess_extension(mime_type: Optional[str], fallback: str) -> str:
    if mime_type:
        ext = mimetypes.guess_extension(mime_type)
        if ext:
            return ext
    if fallback.startswith("."):
        return fallback
    return f".{fallback}"


def build_default_name(kind: str, ext: str, idx: Optional[int] = None) -> str:
    base = kind
    if idx is not None:
        base = f"{base}{idx}"
    return f"{base}{ext}"


async def download_file_atomic(file: File, dest_path: Path, retries: int = 3) -> Path:
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = dest_path.with_suffix(dest_path.suffix + ".part")

    last_exc: Optional[Exception] = None
    for attempt in range(1, retries + 1):
        try:
            if tmp_path.exists():
                try:
                    tmp_path.unlink()
                except Exception:
                    pass
            await file.download_to_drive(custom_path=str(tmp_path))
            os.replace(tmp_path, dest_path)
            return dest_path
        except (NetworkError, TelegramError) as e:
            last_exc = e
            logger.warning("Download attempt %s failed for %s: %s", attempt, dest_path.name, e)
            await asyncio.sleep(min(2 ** (attempt - 1), 5))
        except Exception as e:
            last_exc = e
            logger.exception("Unexpected error while downloading %s: %s", dest_path.name, e)
            await asyncio.sleep(1)
    raise RuntimeError(f"Failed to download file after {retries} attempts: {dest_path}") from last_exc


def build_filename(
    *,
    template: str,
    message: Message,
    chat_label: str,
    original_name: Optional[str],
    kind: str,
    idx: Optional[int] = None,
    ext_fallback: str = "",
) -> str:
    date_str = dt_to_str_utc(message.date or datetime.now(timezone.utc))
    msgid = message.message_id

    name: str
    if original_name:
        name = original_name
    else:
        name = build_default_name(kind, ext_fallback, idx)

    try:
        final = template.format(date=date_str, chat=chat_label, msgid=msgid, name=name)
    except Exception:
        final = f"{date_str}_{chat_label}_{msgid}_{name}"
    return sanitize_for_fs(final)


def get_chat_label(chat: Chat) -> str:
    if chat.username:
        return sanitize_for_fs(chat.username)
    if chat.title:
        return sanitize_for_fs(chat.title)
    return str(chat.id)


def extract_media(message: Message, handle_stickers: bool) -> List[MediaInfo]:
    media: List[MediaInfo] = []

    if message.photo:
        size: PhotoSize = message.photo[-1]
        media.append(
            MediaInfo(
                file_id=size.file_id,
                file_unique_id=size.file_unique_id,
                suggested_name=None,
                mime_type="image/jpeg",
                kind="photo",
            )
        )
    elif message.video:
        v = message.video
        media.append(
            MediaInfo(
                file_id=v.file_id,
                file_unique_id=v.file_unique_id,
                suggested_name=getattr(v, "file_name", None),
                mime_type=getattr(v, "mime_type", None),
                kind="video",
            )
        )
    elif message.document:
        d = message.document
        media.append(
            MediaInfo(
                file_id=d.file_id,
                file_unique_id=d.file_unique_id,
                suggested_name=getattr(d, "file_name", None),
                mime_type=getattr(d, "mime_type", None),
                kind="document",
            )
        )
    elif message.audio:
        a = message.audio
        media.append(
            MediaInfo(
                file_id=a.file_id,
                file_unique_id=a.file_unique_id,
                suggested_name=getattr(a, "file_name", None),
                mime_type=getattr(a, "mime_type", None),
                kind="audio",
            )
        )
    elif message.voice:
        v = message.voice
        media.append(
            MediaInfo(
                file_id=v.file_id,
                file_unique_id=v.file_unique_id,
                suggested_name=None,
                mime_type=getattr(v, "mime_type", None) or "audio/ogg",
                kind="voice",
            )
        )
    elif message.video_note:
        vn = message.video_note
        media.append(
            MediaInfo(
                file_id=vn.file_id,
                file_unique_id=vn.file_unique_id,
                suggested_name=None,
                mime_type="video/mp4",
                kind="video_note",
            )
        )
    elif message.animation:
        an = message.animation
        media.append(
            MediaInfo(
                file_id=an.file_id,
                file_unique_id=an.file_unique_id,
                suggested_name=getattr(an, "file_name", None),
                mime_type=getattr(an, "mime_type", None) or "video/mp4",
                kind="animation",
            )
        )
    elif handle_stickers and message.sticker:
        st = message.sticker
        mime: Optional[str]
        if st.is_animated:  # .tgs (lottie) or .webm (video)
            mime = "video/webm" if getattr(st, "is_video", False) else "application/x-tgsticker"
        else:
            mime = "image/webp"
        suggested = None
        media.append(
            MediaInfo(
                file_id=st.file_id,
                file_unique_id=st.file_unique_id,
                suggested_name=suggested,
                mime_type=mime,
                kind="sticker",
            )
        )

    return media


def ensure_unique_path(base_path: Path) -> Path:
    if not base_path.exists():
        return base_path
    stem = base_path.stem
    suffix = base_path.suffix
    parent = base_path.parent
    idx = 1
    while True:
        candidate = parent / f"{stem}_{idx}{suffix}"
        if not candidate.exists():
            return candidate
        idx += 1


async def process_single_message(
    *,
    message: Message,
    config: Config,
    context: ContextTypes.DEFAULT_TYPE,
    group_folder: Optional[Path] = None,
) -> List[Path]:
    chat = message.chat
    chat_label = get_chat_label(chat)

    media_items = extract_media(message, config.handle_stickers)
    if not media_items:
        return []

    saved_paths: List[Path] = []

    for idx, m in enumerate(media_items, start=1):
        # Duplicate check
        if config.skip_duplicates:
            downloaded_keys: set[str] = context.application_data.setdefault("downloaded_keys", set())  # type: ignore
            key = f"{chat.id}:{m.file_unique_id}"
            if key in downloaded_keys:
                logger.info("Skipping duplicate media (key=%s)", key)
                continue

        # Build base directory
        base_dir = config.download_dir
        if config.save_by_chat_subdir:
            base_dir = base_dir / chat_label

        if group_folder is not None:
            base_dir = base_dir / group_folder

        # Decide extension
        fallback_map = {
            "photo": ".jpg",
            "video": ".mp4",
            "document": "",
            "audio": ".mp3",
            "voice": ".ogg",
            "video_note": ".mp4",
            "animation": ".mp4",
            "sticker": ".webp",
        }
        ext = guess_extension(m.mime_type, fallback_map.get(m.kind, ""))

        # Use suggested_name if it has extension else build default
        original_name = m.suggested_name
        if original_name and not os.path.splitext(original_name)[1]:
            original_name += ext
        filename = build_filename(
            template=config.filename_template,
            message=message,
            chat_label=chat_label,
            original_name=original_name,
            kind=m.kind,
            idx=None if len(media_items) == 1 else idx,
            ext_fallback=ext,
        )

        dest_path = base_dir / filename
        dest_path = ensure_unique_path(dest_path)

        try:
            file_obj = await context.bot.get_file(m.file_id)
            saved = await download_file_atomic(file_obj, dest_path)
            logger.info("Saved: %s", saved)
            saved_paths.append(saved)
            if config.skip_duplicates:
                downloaded_keys.add(key)  # type: ignore
        except Exception as e:
            logger.error("Failed to save media for message %s: %s", message.message_id, e)

    return saved_paths


def schedule_group_job(
    *,
    context: CallbackContext,
    config: Config,
    chat_id: int,
    group_id: str,
):
    key = (chat_id, group_id)
    jobs: Dict[Tuple[int, str], any] = context.chat_data.setdefault("media_group_jobs", {})  # type: ignore

    # Cancel previous job if any
    prev = jobs.get(key)
    if prev:
        try:
            prev.schedule_removal()
        except Exception:
            pass

    jobs[key] = context.job_queue.run_once(
        callback=process_group_job,
        when=config.media_group_debounce_secs,
        chat_id=chat_id,
        data={"chat_id": chat_id, "group_id": group_id, "config": config},
        name=f"group_{chat_id}_{group_id}",
    )


async def process_group_job(context: CallbackContext) -> None:
    data = context.job.data or {}
    chat_id: int = data["chat_id"]
    group_id: str = data["group_id"]
    config: Config = data["config"]

    messages_map: Dict[str, List[Message]] = context.chat_data.setdefault("media_groups", {})  # type: ignore
    key = f"{chat_id}:{group_id}"
    msgs = messages_map.pop(key, [])

    # Remove job record
    jobs: Dict[Tuple[int, str], any] = context.chat_data.setdefault("media_group_jobs", {})  # type: ignore
    jobs.pop((chat_id, group_id), None)

    if not msgs:
        return

    # Determine group folder name using first message
    first_msg = msgs[0]
    chat_label = get_chat_label(first_msg.chat)
    date_str = dt_to_str_utc(first_msg.date or datetime.now(timezone.utc))
    group_folder_name = sanitize_for_fs(f"{date_str}_{group_id}")

    for msg in msgs:
        try:
            await process_single_message(
                message=msg, config=config, context=context, group_folder=Path(group_folder_name)
            )
        except Exception as e:
            logger.error("Error processing message in group %s: %s", group_id, e)


async def handle_channel_post(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    config: Config = context.application.bot_data.get("config")  # type: ignore
    message = update.channel_post
    if not message:
        return

    chat = message.chat
    if chat.type != ChatType.CHANNEL:
        return

    if not config or not config.is_allowed_channel(chat.id):
        logger.debug("Ignoring post from non-allowed channel: %s", chat.id)
        return

    if message.media_group_id:
        messages_map: Dict[str, List[Message]] = context.chat_data.setdefault("media_groups", {})  # type: ignore
        key = f"{chat.id}:{message.media_group_id}"
        bucket = messages_map.setdefault(key, [])
        bucket.append(message)
        schedule_group_job(context=context, config=config, chat_id=chat.id, group_id=message.media_group_id)
    else:
        await process_single_message(message=message, config=config, context=context)


async def handle_edited_channel_post(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    config: Config = context.application.bot_data.get("config")  # type: ignore
    message = update.edited_channel_post
    if not message:
        return

    chat = message.chat
    if chat.type != ChatType.CHANNEL:
        return

    if not config or not config.is_allowed_channel(chat.id):
        logger.debug("Ignoring edited post from non-allowed channel: %s", chat.id)
        return

    # Treat edited posts similarly; media groups are unlikely here but handle anyway
    if message.media_group_id:
        messages_map: Dict[str, List[Message]] = context.chat_data.setdefault("media_groups", {})  # type: ignore
        key = f"{chat.id}:{message.media_group_id}"
        bucket = messages_map.setdefault(key, [])
        bucket.append(message)
        schedule_group_job(context=context, config=config, chat_id=chat.id, group_id=message.media_group_id)
    else:
        await process_single_message(message=message, config=config, context=context)


def register_handlers(app: Application, config: Config) -> None:
    app.bot_data["config"] = config
    app.add_handler(ChannelPostHandler(handle_channel_post))
    app.add_handler(EditedChannelPostHandler(handle_edited_channel_post))
