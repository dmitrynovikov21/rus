# Аудио-платформы требуют другого формата скачивания
AUDIO_PLATFORMS = [
    'soundcloud', 'spotify', 'bandcamp', 'mixcloud',
    'audiomack', 'deezer', 'yandexmusic', 'applemusic'
]

def is_audio_only_url(url: str) -> bool:
    """Проверяет является ли URL аудио-платформой."""
    url_lower = url.lower()
    return any(platform in url_lower for platform in AUDIO_PLATFORMS)
