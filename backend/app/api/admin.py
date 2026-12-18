from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List, Optional

from ..core.database import get_db
from ..core.config import get_settings
from ..models.schemas import SettingResponse, SettingUpdate
from ..models.models import Setting
from ..services.player import get_player_service

router = APIRouter(prefix="/admin", tags=["admin"])
settings = get_settings()


# Simple auth - in production, use proper JWT
def verify_admin(password: str):
    """Verify admin password"""
    if password != settings.ADMIN_PASSWORD:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid admin password"
        )
    return True


@router.get("/settings")
def get_all_settings(
    password: str,
    db: Session = Depends(get_db)
):
    """Get all settings (admin only)"""
    verify_admin(password)

    db_settings = db.query(Setting).all()

    # Also include config settings
    config_settings = {
        "APP_NAME": settings.APP_NAME,
        "DEBUG": settings.DEBUG,
        "MUSIC_DIR": settings.MUSIC_DIR,
        "DEFAULT_VOLUME": settings.DEFAULT_VOLUME,
        "TRACK_COOLDOWN": settings.TRACK_COOLDOWN,
        "YOUTUBE_ENABLED": settings.YOUTUBE_ENABLED,
        "KIOSK_MODE": settings.KIOSK_MODE,
        "IDLE_TIMEOUT": settings.IDLE_TIMEOUT,
    }

    return {
        "config": config_settings,
        "database": [
            {"key": s.key, "value": s.value, "updated_at": s.updated_at}
            for s in db_settings
        ]
    }


@router.post("/settings")
def update_setting(
    setting: SettingUpdate,
    password: str,
    db: Session = Depends(get_db)
):
    """Update a setting (admin only)"""
    verify_admin(password)

    db_setting = db.query(Setting).filter(Setting.key == setting.key).first()

    if db_setting:
        db_setting.value = setting.value
    else:
        db_setting = Setting(key=setting.key, value=setting.value)
        db.add(db_setting)

    db.commit()
    db.refresh(db_setting)

    return {"message": "Setting updated", "setting": db_setting}


@router.post("/scan")
def trigger_scan(password: str):
    """Start a library scan in the background (admin only)"""
    verify_admin(password)

    from ..services.music_scanner import start_background_scan
    if not start_background_scan():
        raise HTTPException(status_code=409, detail="Scan already running")

    return {"message": "Scan started"}


@router.get("/stats")
def get_admin_stats(
    password: str,
    db: Session = Depends(get_db)
):
    """Get admin statistics"""
    verify_admin(password)

    from ..models.models import Artist, Album, Song, PlayHistory

    # Library stats
    artist_count = db.query(Artist).count()
    album_count = db.query(Album).count()
    song_count = db.query(Song).count()

    # Play stats
    total_plays = db.query(PlayHistory).count()

    # Top songs
    top_songs = db.query(Song).order_by(Song.play_count.desc()).limit(10).all()

    return {
        "library": {
            "artists": artist_count,
            "albums": album_count,
            "songs": song_count
        },
        "plays": {
            "total": total_plays,
            "top_songs": [
                {
                    "id": s.id,
                    "title": s.title,
                    "artist": s.artist.name if s.artist else None,
                    "play_count": s.play_count
                }
                for s in top_songs
            ]
        },
        "cooldown": get_player_service().cooldown,
        "controls_enabled": get_player_service().controls_enabled
    }


@router.post("/volume")
def set_system_volume(
    volume: int,
    password: str
):
    """Set system volume (admin only)"""
    verify_admin(password)

    if volume < 0 or volume > 100:
        raise HTTPException(status_code=400, detail="Volume must be between 0 and 100")

    player = get_player_service()
    player.set_volume(volume)

    return {"message": f"Volume set to {volume}", "volume": volume}


@router.post("/next")
def skip_song(password: str):
    """Skip to the next queued song (admin only)"""
    verify_admin(password)
    get_player_service().next_song()
    return {"message": "Next song"}


@router.post("/controls")
def set_controls(enabled: bool, password: str):
    """Let visitors pause/resume or not (admin only, resets on restart)"""
    verify_admin(password)
    get_player_service().controls_enabled = enabled
    return {"message": f"Player controls {'enabled' if enabled else 'disabled'}", "enabled": enabled}


@router.post("/cooldown")
def set_cooldown(
    seconds: int,
    password: str
):
    """Set seconds between added tracks, 0 disables (admin only)"""
    verify_admin(password)

    if seconds < 0:
        raise HTTPException(status_code=400, detail="Cooldown must be 0 or more seconds")

    # Note: This only updates runtime state
    # For persistence, set TRACK_COOLDOWN in .env
    get_player_service().cooldown = seconds

    return {"message": f"Cooldown set to {seconds}s", "cooldown": seconds}


@router.post("/shutdown")
def shutdown_system(
    password: str
):
    """Shutdown the system (admin only)"""
    verify_admin(password)

    import os
    import platform

    # Stop player first
    get_player_service().stop()

    # Shutdown system
    system = platform.system()
    if system == "Linux":
        os.system("sudo shutdown -h now")
    elif system == "Windows":
        os.system("shutdown /s /t 0")

    return {"message": "Shutting down..."}


@router.post("/restart")
def restart_system(
    password: str
):
    """Restart the system (admin only)"""
    verify_admin(password)

    import os
    import platform

    # Stop player first
    get_player_service().stop()

    # Restart system
    system = platform.system()
    if system == "Linux":
        os.system("sudo reboot")
    elif system == "Windows":
        os.system("shutdown /r /t 0")

    return {"message": "Restarting..."}
