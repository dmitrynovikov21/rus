"""
Keyboards for Bot Downloader.
"""

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder


def build_channel_filter_keyboard(selected_media: str = 'all', selected_limit: int = 10) -> InlineKeyboardMarkup:
    """
    Build keyboard for configuring channel download settings.
    """
    builder = InlineKeyboardBuilder()

    # Media Type Selection
    media_types = {
        'all': 'Все медиа',
        'photo': 'Только Фото',
        'video': 'Только Видео'
    }

    for key, label in media_types.items():
        is_selected = "✅ " if selected_media == key else ""
        builder.button(
            text=f"{is_selected}{label}",
            callback_data=f"filter_media:{key}"
        )
    
    builder.adjust(3) # Row of 3 buttons

    # Limit Selection
    limits = [10, 50, 100]
    limit_buttons = []
    for limit in limits:
        is_selected = "✅ " if selected_limit == limit else ""
        limit_buttons.append(
            InlineKeyboardButton(
                text=f"{is_selected}{limit} шт.",
                callback_data=f"channel_limit:{limit}"
            )
        )
    builder.row(*limit_buttons)

    # Action Buttons
    builder.row(
        InlineKeyboardButton(
            text="🚀 НАЧАТЬ СКАЧИВАНИЕ",
            callback_data="channel_start"
        )
    )
    
    return builder.as_markup()


def build_archive_period_keyboard() -> InlineKeyboardMarkup:
    """
    Build keyboard for selecting archive period (text-only dump).
    """
    builder = InlineKeyboardBuilder()
    
    builder.button(text="За неделю", callback_data="archive_period:week")
    builder.button(text="За месяц", callback_data="archive_period:month")
    builder.button(text="За 3 месяца", callback_data="archive_period:3months")
    builder.button(text="Все посты (Max 1000)", callback_data="archive_period:all")
    
    builder.adjust(2) # 2 columns
    
    builder.row(
        InlineKeyboardButton(text="✏️ Указать количество", callback_data="archive_period:custom")
    )
    
    builder.row(
        InlineKeyboardButton(text="🏠 Главное меню", callback_data="main_menu")
    )
    
    return builder.as_markup()
