"""
Handlers for Compressor Bot.
Offers 3 compression levels: Light (-30%), Medium (-50%), Hard (-80%).
"""

from uuid import uuid4

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.types import Message, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup

from common import (
    get_logger,
    SimpleBroker,
    get_settings,
)
from common.schemas import CompressionTask

logger = get_logger(__name__)
router = Router()
settings = get_settings()

# File size limits
MAX_FILE_SIZE_MB = 500
MAX_FILE_SIZE_BYTES = MAX_FILE_SIZE_MB * 1024 * 1024

# Supported formats
SUPPORTED_VIDEO = [".mp4", ".mov", ".avi", ".mkv", ".webm"]
SUPPORTED_IMAGE = [".jpg", ".jpeg", ".png", ".webp"]
SUPPORTED_PDF = [".pdf"]


def get_compression_keyboard(file_id: str, file_type: str) -> InlineKeyboardMarkup:
    """Build compression level keyboard."""
    buttons = [
        [
            InlineKeyboardButton(
                text="📉 Немного (-30%)",
                callback_data=f"compress:light:{file_type}:{file_id[:24]}",
            )
        ],
        [
            InlineKeyboardButton(
                text="⚖️ Средне (-50%)",
                callback_data=f"compress:medium:{file_type}:{file_id[:24]}",
            )
        ],
        [
            InlineKeyboardButton(
                text="🧱 Сильно (-80%)",
                callback_data=f"compress:hard:{file_type}:{file_id[:24]}",
            )
        ],
        [
            InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_compress"),
        ],
    ]
    return InlineKeyboardMarkup(inline_keyboard=buttons)


@router.message(CommandStart())
async def cmd_start(message: Message) -> None:
    """Handle /start command."""
    await message.answer(
        "📉 <b>Media Compressor Bot</b>\n\n"
        "Сжимаю файлы на 30-80% без потери качества!\n\n"
        "🎬 <b>Видео:</b>\n"
        "▫️ Легкое: -30%, сохраняет разрешение\n"
        "▫️ Среднее: -50%, 4K→1080p\n"
        "▫️ Сильное: -80%, до 720p\n\n"
        "🖼 <b>Фото:</b>\n"
        "▫️ Умное сжатие JPEG/WEBP\n"
        "▫️ Ресайз больших изображений\n\n"
        "📄 <b>PDF:</b>\n"
        "▫️ Оптимизация для экрана\n"
        "▫️ Сжатие изображений внутри\n\n"
        "📤 Отправьте файл, чтобы начать!",
        parse_mode="HTML",
    )


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    """Handle /help command."""
    await message.answer(
        "📖 <b>Уровни сжатия:</b>\n\n"
        "📉 <b>Легкое (-30%)</b>\n"
        "Минимальные потери качества.\n"
        "Подходит для отправки по email.\n\n"
        "⚖️ <b>Среднее (-50%)</b>\n"
        "Оптимальный баланс размер/качество.\n"
        "Рекомендуется для большинства случаев.\n\n"
        "🧱 <b>Сильное (-80%)</b>\n"
        "Максимальное сжатие.\n"
        "Заметное снижение качества.\n\n"
        "⚠️ <b>Лимиты:</b>\n"
        f"• Максимальный размер: {MAX_FILE_SIZE_MB} МБ",
        parse_mode="HTML",
    )


@router.message(F.document)
async def handle_document(message: Message, db_user_id: int | None = None) -> None:
    """Handle document uploads."""
    doc = message.document
    
    if not doc:
        return
    
    # Check file size
    if doc.file_size and doc.file_size > MAX_FILE_SIZE_BYTES:
        await message.reply(
            f"❌ <b>Файл слишком большой!</b>\n\n"
            f"Максимум: {MAX_FILE_SIZE_MB} МБ\n"
            f"Ваш файл: {doc.file_size / (1024**2):.1f} МБ",
            parse_mode="HTML",
        )
        return
    
    # Determine file type
    file_name = doc.file_name or "file"
    ext = f".{file_name.split('.')[-1].lower()}" if "." in file_name else ""
    
    file_type = None
    if ext in SUPPORTED_VIDEO:
        file_type = "video"
    elif ext in SUPPORTED_IMAGE:
        file_type = "image"
    elif ext in SUPPORTED_PDF:
        file_type = "pdf"
    
    if not file_type:
        await message.reply(
            "❓ <b>Неподдерживаемый формат</b>\n\n"
            "Поддерживаются:\n"
            "• Видео: MP4, MOV, AVI, MKV\n"
            "• Фото: JPG, PNG, WEBP\n"
            "• Документы: PDF",
            parse_mode="HTML",
        )
        return
    
    keyboard = get_compression_keyboard(doc.file_id, file_type)
    
    size_mb = doc.file_size / (1024 ** 2) if doc.file_size else 0
    
    await message.reply(
        f"📁 <b>Файл получен!</b>\n\n"
        f"📝 {file_name}\n"
        f"📊 Размер: {size_mb:.1f} МБ\n"
        f"📂 Тип: {file_type}\n\n"
        "Выберите уровень сжатия:",
        reply_markup=keyboard,
        parse_mode="HTML",
    )
    
    logger.info(
        "file_received",
        file_id=doc.file_id,
        file_type=file_type,
        size_mb=size_mb,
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
            f"Максимум: {MAX_FILE_SIZE_MB} МБ\n"
            f"Ваше видео: {video.file_size / (1024**2):.1f} МБ",
            parse_mode="HTML",
        )
        return
    
    keyboard = get_compression_keyboard(video.file_id, "video")
    
    size_mb = video.file_size / (1024 ** 2) if video.file_size else 0
    
    await message.reply(
        f"🎬 <b>Видео получено!</b>\n\n"
        f"📊 Размер: {size_mb:.1f} МБ\n"
        f"⏱ Длительность: {video.duration} сек\n"
        f"📐 Разрешение: {video.width}x{video.height}\n\n"
        "Выберите уровень сжатия:",
        reply_markup=keyboard,
        parse_mode="HTML",
    )


@router.message(F.photo)
async def handle_photo(message: Message, db_user_id: int | None = None) -> None:
    """Handle photo uploads."""
    photo = message.photo[-1] if message.photo else None
    
    if not photo:
        return
    
    keyboard = get_compression_keyboard(photo.file_id, "image")
    
    await message.reply(
        f"🖼 <b>Фото получено!</b>\n\n"
        f"📐 Размер: {photo.width}x{photo.height}\n\n"
        "Выберите уровень сжатия:",
        reply_markup=keyboard,
        parse_mode="HTML",
    )


@router.callback_query(F.data == "cancel_compress")
async def handle_cancel(callback: CallbackQuery) -> None:
    """Handle cancel button."""
    await callback.message.edit_text("❌ Сжатие отменено.")
    await callback.answer()


@router.callback_query(F.data.startswith("compress:"))
async def handle_compression(callback: CallbackQuery, db_user_id: int | None = None) -> None:
    """Handle compression button click."""
    parts = callback.data.split(":")
    if len(parts) < 4:
        await callback.answer("Ошибка: неверные данные")
        return
    
    _, level, file_type, file_id_prefix = parts
    
    # Get original message with file
    reply_msg = callback.message.reply_to_message
    if not reply_msg:
        await callback.answer("Ошибка: файл не найден")
        return
    
    # Extract file info
    file_id = None
    original_name = "file"
    original_size = 0
    
    if reply_msg.document:
        file_id = reply_msg.document.file_id
        original_name = reply_msg.document.file_name or "document"
        original_size = reply_msg.document.file_size or 0
    elif reply_msg.video:
        file_id = reply_msg.video.file_id
        original_name = reply_msg.video.file_name or "video.mp4"
        original_size = reply_msg.video.file_size or 0
    elif reply_msg.photo:
        file_id = reply_msg.photo[-1].file_id
        original_name = "photo.jpg"
        original_size = reply_msg.photo[-1].file_size or 0
    
    if not file_id:
        await callback.answer("Ошибка: файл не найден")
        return
    
    # Update message
    level_labels = {
        "light": "📉 Легкое (-30%)",
        "medium": "⚖️ Среднее (-50%)",
        "hard": "🧱 Сильное (-80%)",
    }
    
    await callback.message.edit_text(
        f"⏳ <b>Сжатие...</b>\n\n"
        f"📊 Уровень: {level_labels.get(level, level)}\n"
        "Ожидайте результат.",
        parse_mode="HTML",
    )
    
    # Queue task
    task_id = uuid4()
    
    try:
        task = CompressionTask(
            task_id=task_id,
            chat_id=callback.message.chat.id,
            user_id=db_user_id or 0,
            message_id=callback.message.message_id,
            file_id=file_id,
            original_name=original_name,
            original_size=original_size,
            compression_level=level,
        )
        
        async with SimpleBroker(str(settings.redis_url)) as broker:
            await broker.enqueue("compress_queue", task)
        
        logger.info(
            "compression_task_queued",
            task_id=str(task_id),
            level=level,
            file_type=file_type,
        )
        
    except Exception as e:
        logger.error("compression_queue_failed", error=str(e))
        await callback.message.edit_text(
            "❌ <b>Ошибка</b>\n\nПопробуйте позже.",
            parse_mode="HTML",
        )
    
    await callback.answer()

