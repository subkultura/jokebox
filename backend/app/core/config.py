from pydantic_settings import BaseSettings
from functools import lru_cache
from typing import Optional
import os


class Settings(BaseSettings):
    # App
    APP_NAME: str = "Jokebox"
    DEBUG: bool = False
    SECRET_KEY: str = "your-secret-key-change-this"

    # Paths
    BASE_DIR: str = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    MUSIC_DIR: str = os.path.join(BASE_DIR, "music")
    DATABASE_URL: str = f"sqlite:///{os.path.join(BASE_DIR, 'jokebox.db')}"

    # Player
    DEFAULT_VOLUME: int = 80
    MAX_VOLUME: int = 100

    # Cooldown
    TRACK_COOLDOWN: int = 60  # Seconds before another track can be added (0 disables)
    PLAYER_CONTROLS: bool = True  # Visitors may pause/resume

    # YouTube
    YOUTUBE_ENABLED: bool = True
    YOUTUBE_MAX_RESULTS: int = 20
    YOUTUBE_AUDIO_QUALITY: str = "bestaudio/best"
    YOUTUBE_COOKIES_FILE: Optional[str] = None  # Path to cookies JSON file (e.g. cookies/youtube_cookies.json)

    # Admin
    ADMIN_USERNAME: str = "admin"
    ADMIN_PASSWORD: str = "admin"  # Change this!

    # Kiosk Mode
    KIOSK_MODE: bool = True  # Restrict UI for public use
    IDLE_TIMEOUT: int = 300  # Seconds before returning to home screen

    class Config:
        env_file = ".env"
        case_sensitive = True
        extra = "ignore"  # old .env files may still carry removed coin/VLC keys


@lru_cache()
def get_settings():
    return Settings()
