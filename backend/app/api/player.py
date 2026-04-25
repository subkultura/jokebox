from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy.orm import Session
from typing import Optional

from ..core.database import get_db
from ..core.config import get_settings
from ..models.schemas import PlayerCommand, PlayerStatus, SongResponse
from ..services.player import get_player_service
from ..services.credits import get_credit_service

router = APIRouter(prefix="/player", tags=["player"])
settings = get_settings()


@router.get("/status", response_model=PlayerStatus)
def get_status(db: Session = Depends(get_db)):
    """Get current player status"""
    player = get_player_service()
    status = player.get_status()

    # Add credits to status
    credit_service = get_credit_service()
    status.credits = credit_service.get_credits(db)

    return status


@router.post("/play/{song_id}")
def play_song(
    song_id: int,
    db: Session = Depends(get_db)
):
    """Play a song immediately"""
    from ..models.models import Song

    # Check credits
    credit_service = get_credit_service()
    if not credit_service.can_play(db):
        raise HTTPException(status_code=402, detail="Insufficient credits")

    song = db.query(Song).filter(Song.id == song_id).first()
    if not song:
        raise HTTPException(status_code=404, detail="Song not found")

    # Use credits
    if not settings.FREE_PLAY:
        credit_service.use_credits(db)

    # Play song
    player = get_player_service()
    success = player.play_song(
        song_id=song.id,
        title=song.title,
        file_path=song.file_path,
        youtube_id=song.youtube_id,
        source=song.source,
        artist=song.artist.name if song.artist else None,
        duration=song.duration
    )

    if success:
        # Record play
        credit_service.record_play(db, song.id, song.source)
        return {"message": "Playing", "song": SongResponse.model_validate(song)}
    else:
        # Refund credits
        if not settings.FREE_PLAY:
            credit_service.add_credits(db, settings.CREDIT_COST_PER_SONG)
        raise HTTPException(status_code=500, detail="Failed to start playback")


@router.post("/queue/{song_id}")
def queue_song(
    song_id: int,
    db: Session = Depends(get_db)
):
    """Add a song to the queue"""
    from ..models.models import Song

    # Check credits
    credit_service = get_credit_service()
    if not credit_service.can_play(db):
        raise HTTPException(status_code=402, detail="Insufficient credits")

    song = db.query(Song).filter(Song.id == song_id).first()
    if not song:
        raise HTTPException(status_code=404, detail="Song not found")

    # Use credits
    if not settings.FREE_PLAY:
        credit_service.use_credits(db)

    # Add to queue
    player = get_player_service()
    player.add_to_queue(
        song_id=song.id,
        title=song.title,
        file_path=song.file_path,
        youtube_id=song.youtube_id,
        source=song.source,
        artist=song.artist.name if song.artist else None,
        duration=song.duration
    )

    # Record play
    credit_service.record_play(db, song.id, song.source)

    return {"message": "Added to queue", "song": SongResponse.model_validate(song)}


@router.post("/pause")
def pause():
    """Pause playback"""
    player = get_player_service()
    player.pause()
    return {"message": "Paused"}


@router.post("/resume")
def resume():
    """Resume playback"""
    player = get_player_service()
    player.resume()
    return {"message": "Resumed"}


@router.post("/stop")
def stop():
    """Stop playback"""
    player = get_player_service()
    player.stop()
    return {"message": "Stopped"}


@router.post("/next")
def next_song():
    """Skip to next song"""
    player = get_player_service()
    player.next_song()
    return {"message": "Next song"}


@router.post("/previous")
def previous_song():
    """Go to previous song"""
    player = get_player_service()
    player.previous_song()
    return {"message": "Previous song"}


@router.post("/volume/{volume}")
def set_volume(volume: int):
    """Set volume (0-100)"""
    if volume < 0 or volume > 100:
        raise HTTPException(status_code=400, detail="Volume must be between 0 and 100")

    player = get_player_service()
    player.set_volume(volume)
    return {"message": f"Volume set to {volume}", "volume": volume}


@router.get("/volume")
def get_volume():
    """Get current volume"""
    player = get_player_service()
    return {"volume": player.get_volume()}


@router.post("/seek/{position}")
def seek(position: float):
    """Seek to position in seconds"""
    player = get_player_service()
    player.seek(position)
    return {"message": f"Seeked to {position}s"}


@router.get("/queue")
def get_queue():
    """Get current queue"""
    player = get_player_service()
    queue = player.get_queue()

    return {
        "queue": [
            {
                "song_id": item.song_id,
                "title": item.title,
                "artist": item.artist,
                "source": item.source,
                "duration": item.duration
            }
            for item in queue
        ]
    }


@router.delete("/queue/{position}")
def remove_from_queue(position: int):
    """Remove item from queue by position"""
    player = get_player_service()
    player.remove_from_queue(position)
    return {"message": f"Removed item at position {position}"}


@router.delete("/queue")
def clear_queue():
    """Clear the queue"""
    player = get_player_service()
    player.clear_queue()
    return {"message": "Queue cleared"}
