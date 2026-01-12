"""
Message handlers for the Telegram bot.
"""

import asyncio
import re
from uuid import uuid4

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.types import Message, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.fsm.context import FSMContext

from common import (
    Task,
    TaskStatus,
    Platform,
    BotType,
    get_async_session,
    get_logger,
    SimpleBroker,
    get_settings,
    RateLimiter,
    QueueMonitor,
)
from common.schemas import DownloadTaskPayload, TgScraperTask, ChannelValidationTask

# Global instances (initialized once)
_rate_limiter: RateLimiter | None = None
_queue_monitor: QueueMonitor | None = None

# Rate limiting settings
RATE_LIMIT_REQUESTS = 10  # requests per window
RATE_LIMIT_WINDOW = 60    # seconds (1 minute)
MAX_QUEUE_SIZE = 200      # maximum queue length before rejecting


async def get_rate_limiter() -> RateLimiter:
    """Get or create rate limiter instance."""
    global _rate_limiter
    if _rate_limiter is None:
        settings = get_settings()
        _rate_limiter = RateLimiter(str(settings.redis_url))
    return _rate_limiter


async def get_queue_monitor() -> QueueMonitor:
    """Get or create queue monitor instance."""
    global _queue_monitor
    if _queue_monitor is None:
        settings = get_settings()
        _queue_monitor = QueueMonitor(str(settings.redis_url))
    return _queue_monitor


async def check_rate_limit(user_id: int) -> tuple[bool, int]:
    """
    Check if user is rate limited.
    Returns (allowed, seconds_until_reset).
    """
    limiter = await get_rate_limiter()
    allowed, remaining, reset_after = await limiter.check(
        f"user:{user_id}",
        limit=RATE_LIMIT_REQUESTS,
        window=RATE_LIMIT_WINDOW
    )
    return allowed, reset_after


async def check_queue_capacity() -> tuple[bool, int]:
    """
    Check if queue has capacity.
    Returns (has_capacity, current_length).
    """
    monitor = await get_queue_monitor()
    length = await monitor.get_queue_length("downloads_queue")
    return length < MAX_QUEUE_SIZE, length
from services.bot_downloader.states import ChannelParseStates
from services.bot_downloader.keyboards import build_channel_filter_keyboard

logger = get_logger(__name__)
router = Router()

# URL validation patterns
URL_PATTERNS = {
    Platform.YOUTUBE: re.compile(
        r"(?:https?://)?(?:www\.)?(?:youtube\.com/(?:watch\?v=|shorts/)|youtu\.be/)[\w-]+"
    ),
    Platform.INSTAGRAM: re.compile(
        r"(?:https?://)?(?:www\.)?instagram\.com/(?:p|reel|tv|stories)/[\w-]+"
    ),
    Platform.TIKTOK: re.compile(
        r"(?:https?://)?(?:www\.|vm\.|vt\.)?tiktok\.com/.*"
    ),
    Platform.TELEGRAM: re.compile(
        r"(?:https?://)?(?:www\.)?(?:t\.me|telegram\.me)/[\w\d_]+(?:/\d+)?.*"
    ),
}

# Removed ALLOWED_DOMAINS whitelist - accepting all http/https URLs
# since yt-dlp supports 1800+ platforms


def detect_platform(url: str) -> Platform | None:
    """
    Detect video platform from URL.
    """
    for platform, pattern in URL_PATTERNS.items():
        if pattern.search(url):
            return platform
    return Platform.OTHER


def is_valid_url(url: str) -> bool:
    """
    Check if the URL is valid (basic validation).
    Accepts any http/https URL since yt-dlp supports 1800+ sites.
    """
    url = url.strip().lower()
    return url.startswith(("http://", "https://"))


@router.message(CommandStart())
async def cmd_start(message: Message) -> None:
    """Handle /start command."""
    await message.answer(
        "🤖 <b>Telegram Downloader Bot</b>\n\n"
        "Скачивай контент с 1800+ платформ!\n\n"
        "📱 <b>Топ площадки:</b>\n"
        "▫️ YouTube (видео, Shorts, плейлисты)\n"
        "▫️ Instagram (Reels, Stories, IGTV)\n"
        "▫️ TikTok\n"
        "▫️ Twitter/X, Facebook, VK\n"
        "▫️ SoundCloud, Spotify, BandCamp\n"
        "▫️ Vimeo, Twitch, Reddit\n"
        "▫️ Telegram (каналы + текстовые архивы)\n\n"
        "...и ещё 1700+ сайтов!\n\n"
        "Просто отправь ссылку 👇",
        parse_mode="HTML",
    )


@router.callback_query(F.data == "main_menu")
async def handle_main_menu(callback: CallbackQuery, state: FSMContext):
    """Handle main menu button."""
    await state.clear()
    await callback.message.answer(
        "👋 <b>Главное меню</b>\n\n"
        "Поддерживаемые платформы:\n"
        "▫️ YouTube (видео и Shorts)\n"
        "▫️ Instagram (Reels и видео)\n"
        "▫️ TikTok\n"
        "▫️ Telegram (каналы и посты)\n\n"
        "📦 <b>Текстовые архивы Telegram:</b>\n"
        "Просто отправь ссылку на канал и выбери период архивации!\n\n"
        "Отправь мне ссылку на контент 👇",
        parse_mode="HTML",
    )
    await callback.answer()


@router.callback_query(F.data.startswith("parse_channel:"))
async def handle_parse_channel_button(callback: CallbackQuery, state: FSMContext):
    """Handle channel parsing button click."""
    username = callback.data.split(":")[1]
    url = f"https://t.me/{username}"
    
    # Delete the offer message
    await callback.message.delete()
    
    # Redirect to channel validation
    await handle_tg_channel_validation(callback.message, url, state, None)


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(
        "<b>📖 Как пользоваться:</b>\n\n"
        "1. Скопируй ссылку на видео или канал\n"
        "2. Отправь мне ссылку\n\n"
        "<b>Примеры:</b>\n"
        "• YouTube Shorts\n"
        "• Instagram Reels\n"
        "• TikTok Video\n"
        "• Telegram Post (t.me/durov/123)\n"
        "• Telegram Channel (t.me/durov) -> Скачает последние 10 постов архивом\n\n"
        "<b>Архиватор текста:</b>\n"
        "Используйте команду <code>/archive ссылка</code> чтобы получить историю сообщений в JSON/HTML.\n"
        "Пример: <code>/archive https://t.me/durov</code>\n\n"
        "<b>Ограничения:</b>\n"
        "• Максимальный размер файла: 2 GB\n"
        "• Приватные видео не поддерживаются",
        parse_mode="HTML",
    )


@router.message(Command("archive"))
async def cmd_archive(
    message: Message,
    db_user_id: int | None = None
) -> None:
    """Handle /archive command - text-only HTML archive."""
    args = message.text.split(maxsplit=2)  # /archive <channel> [limit]
    if len(args) < 2:
        await message.reply(
            "⚠️ <b>Укажите ссылку на канал</b>\n\n"
            "<b>Использование:</b>\n"
            "<code>/archive t.me/durov</code> - 100 последних постов\n"
            "<code>/archive t.me/durov 500</code> - 500 последних постов\n\n"
            "📝 <i>Архив содержит только текстовые посты (без фото/видео)</i>",
            parse_mode="HTML"
        )
        return

    url = args[1].strip()
    
    # Parse optional limit
    limit = 100  # default
    if len(args) >= 3:
        try:
            limit = int(args[2])
            limit = min(max(limit, 10), 1000)  # Clamp between 10-1000
        except ValueError:
            await message.reply("⚠️ Неверный формат количества постов. Используется значение по умолчанию: 100")
    
    # Simple validation
    if "t.me/" not in url and "@" not in url:
        await message.reply("❌ Это не похоже на ссылку Telegram.")
        return

    username = url.split("/")[-1]
    if username.startswith("@"):
        username = username[1:]

    # Create task
    task_id = uuid4()
    
    msg = await message.reply(
        f"⏳ <b>Добавляю в очередь архивации...</b>\n\n"
        f"📝 Канал: @{username}\n"
        f"📊 Постов: {limit} (только текст)",
        parse_mode="HTML"
    )

    try:
        from common.schemas import ChannelArchiveTask
        
        settings = get_settings()
        payload = ChannelArchiveTask(
            task_id=task_id,
            chat_id=message.chat.id,
            user_id=db_user_id or 0,
            message_id=msg.message_id,
            target_channel=username,
            limit=limit,
            text_only=True  # Always text-only for archive
        )
        
        async with SimpleBroker(str(settings.redis_url)) as broker:
            await broker.enqueue("tg_archive_queue", payload)
        logger.info("archive_task_queued", task_id=str(task_id), channel=username, limit=limit)

    except Exception as e:
        logger.error("archive_queue_failed", error=str(e))
        await msg.edit_text("❌ Ошибка при создании задачи.")


def extract_urls(text: str) -> list[str]:
    """Extract all valid URLs from text."""
    urls = []
    # Basic URL pattern (with protocol)
    pattern = re.compile(r'(https?://\S+)')
    matches = pattern.findall(text)
    
    # Also match t.me links without protocol
    tme_pattern = re.compile(r'(?<!\S)(t\.me/[\w\d_]+(?:/\d+)?)')
    tme_matches = tme_pattern.findall(text)
    
    # Add https:// to t.me links without protocol
    for match in tme_matches:
        matches.append(f"https://{match}")
    
    unique_urls = set()
    for url in matches:
        url = url.strip()
        # Clean up punctuation at end if present
        while url and url[-1] in ',.;:?!)]"\'':
            url = url[:-1]
            
        if is_valid_url(url) and url not in unique_urls:
            unique_urls.add(url)
            urls.append(url)
            
    return urls


@router.message(F.text)
async def handle_url(
    message: Message,
    state: FSMContext,
    db_user_id: int | None = None,
) -> None:
    """
    Handle text messages containing URLs (supports multiple links).
    """
    if not message.text:
        return

    text = message.text.strip()
    
    # Extract all valid URLs
    found_urls = extract_urls(text)
    
    if not found_urls:
        await message.reply(
            "❌ <b>Не найдено ссылок для скачивания</b>\n\n"
            "🤖 Поддерживаем 1800+ платформ!\n\n"
            "📱 Топ площадки:\n"
            "• YouTube, Instagram, TikTok\n"
            "• Twitter/X, Facebook, VK\n"
            "• Telegram (каналы и посты)\n\n"
            "Отправь одну или несколько ссылок 👇",
            parse_mode="HTML",
        )
        return

    # === RATE LIMITING ===
    user_id = message.from_user.id if message.from_user else 0
    allowed, reset_after = await check_rate_limit(user_id)
    
    if not allowed:
        await message.reply(
            f"⏱ <b>Слишком много запросов!</b>\n\n"
            f"Лимит: {RATE_LIMIT_REQUESTS} запросов в минуту.\n"
            f"Подождите {reset_after} сек. и попробуйте снова.",
            parse_mode="HTML",
        )
        logger.warning("rate_limit_hit", user_id=user_id, reset_after=reset_after)
        return

    # === QUEUE CAPACITY CHECK ===
    has_capacity, queue_length = await check_queue_capacity()
    
    if not has_capacity:
        await message.reply(
            "🔥 <b>Сервер перегружен!</b>\n\n"
            f"В очереди уже {queue_length} задач.\n"
            "Попробуйте через несколько минут.",
            parse_mode="HTML",
        )
        logger.warning("queue_full", queue_length=queue_length, max=MAX_QUEUE_SIZE)
        return

    # Limit max links per message to avoid abuse
    MAX_LINKS = 10
    if len(found_urls) > MAX_LINKS:
        await message.reply(
            f"⚠️ <b>Слишком много ссылок!</b>\n"
            f"Обработаю только первые {MAX_LINKS} из {len(found_urls)}.",
            parse_mode="HTML"
        )
        found_urls = found_urls[:MAX_LINKS]

    # Process Links in Batch
    if len(found_urls) > 1:
        status_msg = await message.reply(
            f"📦 <b>Массовая загрузка ({len(found_urls)} шт.)</b>\n\n"
            f"⏳ Обработка: 0/{len(found_urls)}\n"
            f"🚀 Ожидайте файлы...",
            parse_mode="HTML"
        )
        batch_msg_id = status_msg.message_id
    else:
        status_msg = await message.reply(
            "⏳ <b>Задача в очереди...</b>",
            parse_mode="HTML"
        )
        batch_msg_id = status_msg.message_id

    # Queue Tasks
    batch_total = len(found_urls)
    tasks_queued = 0
    channel_urls = []  # Collect channel links to offer parsing later
    
    for index, url in enumerate(found_urls, 1):
        # Platform detection
        platform = detect_platform(url)
        
        # Collect Telegram Channels for separate handling
        if platform == Platform.TELEGRAM:
            clean_url = url.rstrip("/")
            if not re.search(r"/\d+$", clean_url) and "/c/" not in clean_url:
                # This is a channel link, not a post
                if len(found_urls) == 1:
                    # Single channel link - redirect to validation
                    await status_msg.delete()
                    await handle_tg_channel_validation(message, url, state, db_user_id)
                    return
                # Multiple links - save channel for later offer
                channel_urls.append(url)
                continue

        task_id = uuid4()

        try:
            async with get_async_session() as session:
                task = Task(
                    id=task_id,
                    user_id=db_user_id or 0,
                    bot_type=BotType.DOWNLOADER,
                    source_url=url,
                    platform=platform,
                    status=TaskStatus.QUEUED,
                )
                session.add(task)
                await session.commit()
                
            tasks_queued += 1

            # Prepare Payload with Batch Info
            payload = DownloadTaskPayload(
                task_id=task_id,
                url=url,
                chat_id=message.chat.id,
                message_id=batch_msg_id,
                user_id=db_user_id or 0,
                # Batch Metadata
                batch_mode=(batch_total > 1),
                batch_total=batch_total if batch_total > 1 else None,
                batch_index=index if batch_total > 1 else None
            )
            
            # Use context manager to properly close connection
            settings = get_settings()
            async with SimpleBroker(str(settings.redis_url)) as broker:
                await broker.enqueue("downloads_queue", payload)
            
            logger.info("task_queued", task_id=str(task_id), batch_index=index, total=batch_total)

        except Exception as e:
            logger.error("queue_push_failed", task_id=str(task_id), error=str(e))

    # Offer to parse channels found in the message
    if channel_urls:
        for channel_url in channel_urls:
            username = channel_url.rstrip("/").split("/")[-1]
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(
                    text="📥 Скачать архив канала",
                    callback_data=f"parse_channel:{username}"
                )]
            ])
            await message.answer(
                f"📢 <b>Найден канал:</b> @{username}",
                parse_mode="HTML",
                reply_markup=keyboard
            )


async def handle_tg_channel_validation(
    message: Message,
    url: str,
    state: FSMContext,
    db_user_id: int | None = None
) -> None:
    """
    Handle Telegram channel URL by validating accessibility first.
    """
    # Extract username
    username = url.rstrip("/").split("/")[-1]
    if username.startswith("@"):
        username = username[1:]
    
    # Send validation message
    status_msg = await message.reply(
        "⏳ <b>Проверяю доступность канала...</b>",
        parse_mode="HTML"
    )
    
    # Create validation task
    task_id = uuid4()
    
    # Store context in FSM
    await state.set_state(ChannelParseStates.validating)
    await state.update_data(
        task_id=str(task_id),
        message_id=status_msg.message_id,
        chat_id=message.chat.id,
        target_channel=username,
        selected_media='all',
        selected_limit=10,
        db_user_id=db_user_id
    )
    
    # Queue validation task
    try:
        settings = get_settings()
        payload = ChannelValidationTask(
            task_id=task_id,
            chat_id=message.chat.id,
            user_id=db_user_id or 0,
            message_id=status_msg.message_id,
            target_channel=username
        )
        
        async with SimpleBroker(str(settings.redis_url)) as broker:
            await broker.enqueue("tg_validation_queue", payload)
        logger.info("validation_queued", channel=username)
        
        # Worker will edit status_msg with:
        # - Error message if validation fails
        # - Filter keyboard if validation succeeds
        # No action needed here - worker handles the UI update
        
    except Exception as e:
        logger.error("validation_queue_failed", error=str(e))
        await status_msg.edit_text(
            "❌ <b>Ошибка проверки канала</b>\n\nПопробуйте позже.",
            parse_mode="HTML"
        )
        await state.clear()


async def show_channel_filters(
    state: FSMContext,
    message_id: int,
    chat_id: int,
    channel_info: dict = None
) -> None:
    """Show filter selection keyboard."""
    data = await state.get_data()
    
    settings = get_settings()
    from aiogram import Bot
    from aiogram.client.default import DefaultBotProperties
    
    bot = Bot(token=settings.bot_token, default=DefaultBotProperties(parse_mode="HTML"))
    
    await bot.edit_message_text(
        chat_id=chat_id,
        message_id=message_id,
        text="✅ <b>Канал доступен</b>\n\nВыберите параметры скачивания:",
        reply_markup=build_channel_filter_keyboard(
            selected_media=data.get('selected_media', 'all'),
            selected_limit=data.get('selected_limit', 10)
        )
    )
    
    await state.set_state(ChannelParseStates.configuring_filters)
    await bot.session.close()


@router.callback_query(F.data.startswith("archive_period:"))
async def handle_archive_period_selection(
    callback: CallbackQuery,
    state: FSMContext
):
    """Handle archive period selection and start archiving."""
    period = callback.data.split(":")[1]
    data = await state.get_data()
    target_channel = data.get('target_channel', '')
    
    # Determine limit based on period
    period_limits = {
        "week": 50,
        "month": 200,
        "3months": 600,
        "all": 1000,
    }
    
    if period == "custom":
        # Show custom limit selection
        from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
        await callback.message.edit_text(
            f"📦 <b>Текстовый архив</b>\n\n"
            f"Канал: @{target_channel}\n"
            f"Укажите количество постов:",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [
                    InlineKeyboardButton(text="50", callback_data="archive_custom:50"),
                    InlineKeyboardButton(text="100", callback_data="archive_custom:100"),
                    InlineKeyboardButton(text="200", callback_data="archive_custom:200"),
                ],
                [
                    InlineKeyboardButton(text="500", callback_data="archive_custom:500"),
                    InlineKeyboardButton(text="1000", callback_data="archive_custom:1000"),
                ],
                [
                    InlineKeyboardButton(text="⬅️ Назад", callback_data="archive_back_to_period"),
                ]
            ]),
            parse_mode="HTML"
        )
        await callback.answer()
        return
    
    limit = period_limits.get(period, 100)
    
    # Create archive task
    task_id = uuid4()
    
    period_names = {
        "week": "За неделю",
        "month": "За месяц",
        "3months": "За 3 месяца",
        "all": "Все посты",
    }
    period_name = period_names.get(period, "Архив")
    
    await callback.message.edit_text(
        f"⏳ <b>Запускаю архивацию...</b>\n\n"
        f"📝 Канал: @{target_channel}\n"
        f"📅 Период: {period_name}\n"
        f"📊 Постов: ~{limit} (только с текстом)",
        parse_mode="HTML"
    )
    
    try:
        from common.schemas import ChannelArchiveTask
        
        settings = get_settings()
        payload = ChannelArchiveTask(
            task_id=task_id,
            chat_id=callback.message.chat.id,
            user_id=data.get('db_user_id', 0),
            message_id=callback.message.message_id,
            target_channel=target_channel,
            limit=limit,
            text_only=True
        )
        
        async with SimpleBroker(str(settings.redis_url)) as broker:
            await broker.enqueue("tg_archive_queue", payload)
        logger.info("archive_task_queued", task_id=str(task_id), channel=target_channel, period=period, limit=limit)
        
    except Exception as e:
        logger.error("archive_queue_failed", error=str(e))
        await callback.message.edit_text("❌ Ошибка при создании задачи.")
    
    await state.clear()
    await callback.answer()


@router.callback_query(F.data == "archive_back_to_period")
async def handle_back_to_period(
    callback: CallbackQuery,
    state: FSMContext
):
    """Handle back button - return to period selection."""
    data = await state.get_data()
    target_channel = data.get('target_channel', '')
    
    from services.bot_downloader.keyboards import build_archive_period_keyboard
    
    await callback.message.edit_text(
        f"📦 <b>Создаём текстовый архив</b>\n\n"
        f"Канал: @{target_channel}\n"
        f"Выберите период:",
        reply_markup=build_archive_period_keyboard(),
        parse_mode="HTML"
    )
    await callback.answer()


@router.callback_query(F.data.startswith("archive_custom:"))
async def handle_archive_custom_limit(
    callback: CallbackQuery,
    state: FSMContext
):
    """Handle custom limit selection."""
    limit = int(callback.data.split(":")[1])
    data = await state.get_data()
    target_channel = data.get('target_channel', '')
    
    task_id = uuid4()
    
    await callback.message.edit_text(
        f"⏳ <b>Запускаю архивацию...</b>\n\n"
        f"📝 Канал: @{target_channel}\n"
        f"📊 Постов: {limit} (только с текстом)",
        parse_mode="HTML"
    )
    
    try:
        from common.schemas import ChannelArchiveTask
        
        settings = get_settings()
        payload = ChannelArchiveTask(
            task_id=task_id,
            chat_id=callback.message.chat.id,
            user_id=data.get('db_user_id', 0),
            message_id=callback.message.message_id,
            target_channel=target_channel,
            limit=limit,
            text_only=True
        )
        
        async with SimpleBroker(str(settings.redis_url)) as broker:
            await broker.enqueue("tg_archive_queue", payload)
        logger.info("archive_task_queued", task_id=str(task_id), channel=target_channel, limit=limit)
        
    except Exception as e:
        logger.error("archive_queue_failed", error=str(e))
        await callback.message.edit_text("❌ Ошибка при создании задачи.")
    
    await state.clear()
    await callback.answer()


@router.callback_query(F.data.startswith("filter_media:"))
async def handle_media_filter_selection(
    callback: CallbackQuery,
    state: FSMContext
) -> None:
    """Handle media type filter selection."""
    media_type = callback.data.split(":")[1]
    
    # Update FSM data
    await state.update_data(selected_media=media_type)
    data = await state.get_data()
    
    # Update keyboard
    await callback.message.edit_reply_markup(
        reply_markup=build_channel_filter_keyboard(
            selected_media=media_type,
            selected_limit=data.get('selected_limit', 10)
        )
    )
    
    await callback.answer(f"Выбран фильтр: {media_type}")


@router.callback_query(F.data.startswith("channel_limit:"))
async def handle_limit_selection(
    callback: CallbackQuery,
    state: FSMContext
) -> None:
    """Handle message limit selection."""
    limit = int(callback.data.split(":")[1])
    
    # Update FSM data
    await state.update_data(selected_limit=limit)
    data = await state.get_data()
    
    # Update keyboard
    await callback.message.edit_reply_markup(
        reply_markup=build_channel_filter_keyboard(
            selected_media=data.get('selected_media', 'all'),
            selected_limit=limit
        )
    )
    
    await callback.answer(f"Выбрано файлов: {limit}")


@router.callback_query(F.data == "channel_start")
async def handle_channel_start(
    callback: CallbackQuery,
    state: FSMContext
) -> None:
    """Start channel scraping with selected filters."""
    data = await state.get_data()
    
    # Update message
    await callback.message.edit_text(
        f"🚀 <b>Запускаю скачивание...</b>\n\n"
        f"Канал: <code>{data['target_channel']}</code>\n"
        f"Фильтр: {data['selected_media']}\n"
        f"Количество: {data['selected_limit']}",
        parse_mode="HTML"
    )
    
    # Create task
    task_id = uuid4()
    
    try:
        # Queue scraping task
        settings = get_settings()
        payload = TgScraperTask(
            task_id=task_id,
            chat_id=data['chat_id'],
            user_id=data.get('db_user_id', 0),
            message_id=callback.message.message_id,
            target_channel=data['target_channel'],
            limit_messages=data['selected_limit'],
            offset_id=0,
            media_filter=data['selected_media'],
            has_protected_content=data.get('has_protected_content', False)
        )
        
        async with SimpleBroker(str(settings.redis_url)) as broker:
            await broker.enqueue("tg_scraper_tasks", payload)
        logger.info(
            "scraper_task_queued",
            task_id=str(task_id),
            channel=data['target_channel'],
            filter=data['selected_media'],
            limit=data['selected_limit']
        )
        
        await state.set_state(ChannelParseStates.processing)
        
    except Exception as e:
        logger.error("scraper_queue_failed", error=str(e))
        await callback.message.edit_text(
            "❌ <b>Ошибка</b>\n\nНе удалось запустить скачивание.",
            parse_mode="HTML"
        )
        await state.clear()
    
    await callback.answer()
