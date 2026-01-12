"""
Channel Access Validator.
"""

from pyrogram import Client
from pyrogram.errors import (
    ChannelPrivate,
    UsernameInvalid,
    UsernameNotOccupied,
    FloodWait,
    UserBannedInChannel
)
from pyrogram.types import Chat


async def validate_channel_access(client: Client, channel_username: str) -> dict:
    """
    Check if the channel exists and is accessible.
    
    Returns:
        dict: {
            "accessible": bool,
            "channel_info": dict | None,
            "error_code": str | None,
            "error_message": str | None
        }
    """
    try:
        # Resolve username
        chat: Chat = await client.get_chat(channel_username)
        
        # Check basic properties
        # Note: 'chat.type' is an Enum in Pyrogram, str comparison works via magic methods usually, 
        # but better to rely on properties.
        
        info = {
            "id": chat.id,
            "title": chat.title,
            "username": chat.username,
            "members_count": chat.members_count,
            "description": chat.description
        }
        
        # Check if we can read messages (try to get 1 message)
        try:
            async for _ in client.get_chat_history(chat.id, limit=1):
                break
        except Exception:
            return {
                "accessible": False,
                "error_code": "private",
                "error_message": "Не удалось прочитать историю сообщений.",
                "channel_info": info
            }

        return {
            "accessible": True,
            "channel_info": info,
            "error_code": None,
            "error_message": None
        }

    except (UsernameInvalid, UsernameNotOccupied):
        return {
            "accessible": False,
            "error_code": "not_found",
            "error_message": "Канал с таким юзернеймом не найден."
        }
    except ChannelPrivate:
        return {
            "accessible": False,
            "error_code": "private",
            "error_message": "Это приватный канал или вы в нем забанены."
        }
    except UserBannedInChannel:
        return {
            "accessible": False,
            "error_code": "banned",
            "error_message": "Аккаунт бота заблокирован в этом канале."
        }
    except FloodWait as e:
        return {
            "accessible": False,
            "error_code": "flood_wait",
            "error_message": str(e.value)
        }
    except Exception as e:
        return {
            "accessible": False,
            "error_code": "unknown",
            "error_message": str(e)
        }
