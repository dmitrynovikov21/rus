"""
Message handlers for Converter Bot.
Detects file type and shows appropriate conversion options.
"""

import json
from uuid import uuid4
from typing import Optional

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.types import Message, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Document

from common import (
    get_logger,
    SimpleBroker,
    get_settings,
    BotType,
)
from common.schemas import ConversionTask

logger = get_logger(__name__)
router = Router()
settings = get_settings()

# File size limits
MAX_FILE_SIZE_MB = 200
MAX_FILE_SIZE_BYTES = MAX_FILE_SIZE_MB * 1024 * 1024

# MIME type to format mapping
MIME_CATEGORIES = {
    # Images
    "image/jpeg": "image",
    "image/png": "image",
    "image/webp": "image",
    "image/heic": "image",
    "image/heif": "image",
    "image/gif": "image",
    # Documents
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "document",  # docx
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "document",  # xlsx
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": "document",  # pptx
    "application/msword": "document",  # doc
    "application/vnd.ms-excel": "document",  # xls
    "application/vnd.ms-powerpoint": "document",  # ppt
    "text/plain": "document",  # txt
    "application/rtf": "document",  # rtf
    # Audio
    "audio/ogg": "audio",
    "audio/mpeg": "audio",
    "audio/mp3": "audio",
    "audio/wav": "audio",
    "audio/x-wav": "audio",
    "audio/flac": "audio",
    "audio/aac": "audio",
    # Video
    "video/mp4": "video",
    "video/quicktime": "video",  # mov
    "video/x-matroska": "video",  # mkv
    "video/webm": "video",
    "video/avi": "video",
}

# Conversion options by category
CONVERSION_OPTIONS = {
    "image": [
        ("PNG", "to_png"),
        ("JPG", "to_jpg"),
        ("WEBP", "to_webp"),
        ("PDF", "to_pdf"),
        ("ICO", "to_ico"),
    ],
    "document": [
        ("PDF", "to_pdf"),
    ],
    "audio": [
        ("MP3", "to_mp3"),
        ("WAV", "to_wav"),
        ("OGG", "to_ogg"),
    ],
    "video": [
        ("MP3 (извлечь аудио)", "extract_audio"),
        ("GIF", "to_gif"),
        ("MP4", "to_mp4"),
    ],
}

# Queue names by category
QUEUE_NAMES = {
    "image": "images_queue",
    "document": "docs_queue",
    "audio": "media_queue",
    "video": "media_queue",
}


def detect_category(mime_type: str, file_name: str) -> Optional[str]:
    """Detect file category from MIME type or file extension."""
    # Try MIME type first
    if mime_type in MIME_CATEGORIES:
        return MIME_CATEGORIES[mime_type]
    
    # Fallback to extension
    ext = file_name.lower().split(".")[-1] if "." in file_name else ""
    
    ext_mapping = {
        # Images
        "jpg": "image", "jpeg": "image", "png": "image", 
        "webp": "image", "heic": "image", "heif": "image", "gif": "image",
        # Documents
        "docx": "document", "doc": "document", "xlsx": "document", 
        "xls": "document", "pptx": "document", "ppt": "document",
        "txt": "document", "rtf": "document",
        # Audio
        "ogg": "audio", "mp3": "audio", "wav": "audio", 
        "flac": "audio", "aac": "audio", "m4a": "audio",
        # Video
        "mp4": "video", "mov": "video", "mkv": "video", 
        "webm": "video", "avi": "video",
    }
    
    return ext_mapping.get(ext)


def build_conversion_keyboard(category: str, file_id: str) -> InlineKeyboardMarkup:
    """Build inline keyboard with conversion options."""
    options = CONVERSION_OPTIONS.get(category, [])
    
    buttons = []
    for label, action in options:
        buttons.append([
            InlineKeyboardButton(
                text=f"📄 {label}",
                callback_data=f"convert:{action}:{file_id[:32]}",
            )
        ])
    
    buttons.append([
        InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_convert"),
    ])
    
    return InlineKeyboardMarkup(inline_keyboard=buttons)


@router.message(CommandStart())
async def cmd_start(message: Message) -> None:
    """Handle /start command."""
    await message.answer(
        "📁 <b>Pocket Office Bot</b>\n\n"
        "Конвертирую файлы в разные форматы!\n\n"
        "📸 <b>Изображения:</b>\n"
        "▫️ JPG, PNG, WEBP, HEIC → любой формат\n"
        "▫️ Изображение → PDF\n\n"
        "📝 <b>Документы:</b>\n"
        "▫️ DOCX, XLSX, PPTX, TXT → PDF\n\n"
        "🎵 <b>Аудио:</b>\n"
        "▫️ Голосовые → MP3\n"
        "▫️ Конвертация между форматами\n\n"
        "🎬 <b>Видео:</b>\n"
        "▫️ Извлечь аудио (MP3)\n"
        "▫️ Видео → GIF\n\n"
        "📤 Отправьте файл, чтобы начать!",
        parse_mode="HTML",
    )


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    """Handle /help command."""
    await message.answer(
        "📖 <b>Как пользоваться:</b>\n\n"
        "1️⃣ Отправьте файл (до 200 МБ)\n"
        "2️⃣ Выберите формат для конвертации\n"
        "3️⃣ Дождитесь результата\n\n"
        "⚠️ <b>Ограничения:</b>\n"
        "• Максимальный размер: 200 МБ\n"
        "• Документы конвертируются в PDF\n"
        "• Видео длиной до 5 мин для GIF",
        parse_mode="HTML",
    )


@router.message(F.document)
async def handle_document(message: Message, db_user_id: int | None = None) -> None:
    """Handle document uploads."""
    doc: Document = message.document
    
    if not doc:
        return
    
    # Check file size
    if doc.file_size and doc.file_size > MAX_FILE_SIZE_BYTES:
        await message.reply(
            f"❌ <b>Файл слишком большой!</b>\n\n"
            f"Максимальный размер: {MAX_FILE_SIZE_MB} МБ\n"
            f"Ваш файл: {doc.file_size / (1024**2):.1f} МБ",
            parse_mode="HTML",
        )
        return
    
    # Detect category
    mime_type = doc.mime_type or ""
    file_name = doc.file_name or "unknown"
    category = detect_category(mime_type, file_name)
    
    if not category:
        await message.reply(
            "❓ <b>Неизвестный формат файла</b>\n\n"
            "Поддерживаемые форматы:\n"
            "• Изображения: JPG, PNG, WEBP, HEIC\n"
            "• Документы: DOCX, XLSX, PPTX, TXT\n"
            "• Аудио: MP3, WAV, OGG, FLAC\n"
            "• Видео: MP4, MOV, MKV, AVI",
            parse_mode="HTML",
        )
        return
    
    # Store file info in message for callback
    keyboard = build_conversion_keyboard(category, doc.file_id)
    
    category_labels = {
        "image": "🖼 Изображение",
        "document": "📄 Документ",
        "audio": "🎵 Аудио",
        "video": "🎬 Видео",
    }
    
    await message.reply(
        f"{category_labels.get(category, '📁 Файл')} получен!\n\n"
        f"📝 <b>{file_name}</b>\n"
        f"📊 Размер: {doc.file_size / 1024:.1f} KB\n\n"
        "Выберите формат для конвертации:",
        reply_markup=keyboard,
        parse_mode="HTML",
    )
    
    logger.info(
        "file_received",
        file_id=doc.file_id,
        file_name=file_name,
        category=category,
        mime_type=mime_type,
    )


@router.message(F.voice)
async def handle_voice(message: Message, db_user_id: int | None = None) -> None:
    """Handle voice messages."""
    voice = message.voice
    
    if not voice:
        return
    
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🎵 MP3", callback_data=f"convert:to_mp3:{voice.file_id[:32]}")],
            [InlineKeyboardButton(text="🔊 WAV", callback_data=f"convert:to_wav:{voice.file_id[:32]}")],
            [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_convert")],
        ]
    )
    
    await message.reply(
        "🎤 <b>Голосовое сообщение получено!</b>\n\n"
        f"⏱ Длительность: {voice.duration} сек\n\n"
        "Выберите формат для конвертации:",
        reply_markup=keyboard,
        parse_mode="HTML",
    )


@router.message(F.video)
async def handle_video(message: Message, db_user_id: int | None = None) -> None:
    """Handle video uploads."""
    video = message.video
    
    if not video:
        return
    
    # Check file size
    if video.file_size and video.file_size > MAX_FILE_SIZE_BYTES:
        await message.reply(
            f"❌ <b>Видео слишком большое!</b>\n\n"
            f"Максимальный размер: {MAX_FILE_SIZE_MB} МБ\n"
            f"Ваше видео: {video.file_size / (1024**2):.1f} МБ",
            parse_mode="HTML",
        )
        return
    
    keyboard = build_conversion_keyboard("video", video.file_id)
    
    await message.reply(
        "🎬 <b>Видео получено!</b>\n\n"
        f"📊 Размер: {video.file_size / (1024**2):.1f} МБ\n"
        f"⏱ Длительность: {video.duration} сек\n\n"
        "Выберите действие:",
        reply_markup=keyboard,
        parse_mode="HTML",
    )


@router.message(F.photo)
async def handle_photo(message: Message, db_user_id: int | None = None) -> None:
    """Handle photo uploads."""
    # Get largest photo
    photo = message.photo[-1] if message.photo else None
    
    if not photo:
        return
    
    keyboard = build_conversion_keyboard("image", photo.file_id)
    
    await message.reply(
        "🖼 <b>Фото получено!</b>\n\n"
        f"📐 Размер: {photo.width}x{photo.height}\n\n"
        "Выберите формат для конвертации:",
        reply_markup=keyboard,
        parse_mode="HTML",
    )


@router.callback_query(F.data == "cancel_convert")
async def handle_cancel(callback: CallbackQuery) -> None:
    """Handle cancel button."""
    await callback.message.edit_text("❌ Конвертация отменена.")
    await callback.answer()


@router.callback_query(F.data.startswith("convert:"))
async def handle_conversion(callback: CallbackQuery, db_user_id: int | None = None) -> None:
    """Handle conversion button click."""
    parts = callback.data.split(":")
    if len(parts) < 3:
        await callback.answer("Ошибка: неверный формат данных")
        return
    
    _, action, file_id_prefix = parts
    
    # Get original message with file
    reply_msg = callback.message.reply_to_message
    if not reply_msg:
        await callback.answer("Ошибка: исходный файл не найден")
        return
    
    # Extract file_id from original message
    file_id = None
    original_name = "file"
    
    if reply_msg.document:
        file_id = reply_msg.document.file_id
        original_name = reply_msg.document.file_name or "document"
    elif reply_msg.voice:
        file_id = reply_msg.voice.file_id
        original_name = "voice.ogg"
    elif reply_msg.video:
        file_id = reply_msg.video.file_id
        original_name = reply_msg.video.file_name or "video.mp4"
    elif reply_msg.photo:
        file_id = reply_msg.photo[-1].file_id
        original_name = "photo.jpg"
    
    if not file_id:
        await callback.answer("Ошибка: файл не найден")
        return
    
    # Determine queue based on action
    if action in ["to_png", "to_jpg", "to_webp", "to_pdf", "to_ico"]:
        queue_name = "images_queue"
    elif action in ["to_mp3", "to_wav", "to_ogg", "extract_audio", "to_gif", "to_mp4"]:
        queue_name = "media_queue"
    else:
        queue_name = "docs_queue"
    
    # Create task
    task_id = uuid4()
    
    # Update message with progress
    await callback.message.edit_text(
        "⏳ <b>Добавлено в очередь...</b>\n\n"
        f"📄 Формат: {action.replace('to_', '').upper()}\n"
        "Ожидайте результат.",
        parse_mode="HTML",
    )
    
    # Queue task
    try:
        task = ConversionTask(
            task_id=task_id,
            chat_id=callback.message.chat.id,
            user_id=db_user_id or 0,
            message_id=callback.message.message_id,
            file_id=file_id,
            original_name=original_name,
            target_format=action,
        )
        
        async with SimpleBroker(str(settings.redis_url)) as broker:
            await broker.enqueue(queue_name, task)
        
        logger.info(
            "conversion_task_queued",
            task_id=str(task_id),
            action=action,
            queue=queue_name,
        )
        
    except Exception as e:
        logger.error("conversion_queue_failed", error=str(e))
        await callback.message.edit_text(
            "❌ <b>Ошибка</b>\n\n"
            "Не удалось добавить в очередь. Попробуйте позже.",
            parse_mode="HTML",
        )
    
    await callback.answer()

