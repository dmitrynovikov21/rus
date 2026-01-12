"""
FSM States for Bot Downloader.
"""

from aiogram.fsm.state import State, StatesGroup


class ChannelParseStates(StatesGroup):
    """States for channel parsing workflow."""
    
    validating = State()          # Checking channel access
    configuring_filters = State() # User selecting media types/limits
    processing = State()          # Task is running
