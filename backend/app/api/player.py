import os

from fastapi import APIRouter, Depends, HTTPException, Path
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..core.database import get_db
from ..models.models import Genre, Song
from ..models.schemas import PlayerStatus, SongResponse
from ..services.player import get_player_service
from ..services.history import record_play
from ..services.youtube import get_youtube_service

router = APIRouter(prefix="/player", tags=["player"])

FILL_COUNT = 5  # Tracks added when the queue screen opens on an empty queue


def check_cooldown():
    """Reject adding a track while the cooldown is running, unless nothing is playing or queued"""
    player = get_player_service()
    if player.current_item is None and not player.queue:
        return
    if player.cooldown_remaining():
        remaining = player.strike()
        raise HTTPException(
            status_code=429,
            detail=f"Wait {remaining}s before adding another track",
            headers={"Retry-After": str(remaining)}
        )


@router.get("/status", response_model=PlayerStatus)
def get_status():
    """Get current player status"""
    status = get_player_service().get_status()
    status.youtube_available = get_youtube_service().available
    return status


@router.get("/stream/local/{song_id}")
def stream_local(song_id: int, db: Session = Depends(get_db)):
    """Serve a library file to the kiosk's audio element"""
    song = db.query(Song).filter(Song.id == song_id, Song.source == 'local').first()
    if not song or not song.file_path or not os.path.exists(song.file_path):
        raise HTTPException(status_code=404, detail="Song not found")
    return FileResponse(song.file_path)


@router.get("/stream/youtube/{video_id}")
def stream_youtube(video_id: str = Path(pattern=r"^[A-Za-z0-9_-]{11}$")):
    """Send the kiosk's audio element to the YouTube audio stream"""
    audio_url = get_youtube_service().get_audio_url(video_id)
    if not audio_url:
        raise HTTPException(status_code=404, detail="Could not get audio stream")
    # shortcut: googlevideo URLs are tied to the server's public IP, so the kiosk must share it (same LAN); proxy the bytes if not
    return RedirectResponse(audio_url)


@router.post("/ended/{track_token}")
def song_ended(track_token: int):
    """Kiosk reports the current track finished (or failed); advances the queue"""
    get_player_service().song_ended(track_token)
    return {"message": "Advanced"}


@router.post("/play/{song_id}")
def play_song(
    song_id: int,
    db: Session = Depends(get_db)
):
    """Play a song now if nothing is playing, otherwise queue it"""
    if get_player_service().current_item:  # never cut off a playing song
        return queue_song(song_id, db)
    check_cooldown()

    song = db.query(Song).filter(Song.id == song_id).first()
    if not song:
        raise HTTPException(status_code=404, detail="Song not found")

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
        player.mark_added()
        record_play(db, song.id, song.source)
        return {"message": "Playing", "song": SongResponse.model_validate(song)}
    else:
        raise HTTPException(status_code=500, detail="Failed to start playback")


@router.post("/queue/{song_id}")
def queue_song(
    song_id: int,
    db: Session = Depends(get_db)
):
    """Add a song to the queue"""
    check_cooldown()

    song = db.query(Song).filter(Song.id == song_id).first()
    if not song:
        raise HTTPException(status_code=404, detail="Song not found")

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

    player.mark_added()
    record_play(db, song.id, song.source)

    return {"message": "Added to queue", "song": SongResponse.model_validate(song)}


def check_controls():
    """Reject pause/resume when admin turned visitor controls off"""
    if not get_player_service().controls_enabled:
        raise HTTPException(status_code=403, detail="Player controls are disabled")


@router.post("/pause")
def pause():
    """Pause playback"""
    check_controls()
    player = get_player_service()
    player.pause()
    return {"message": "Paused"}


@router.post("/resume")
def resume():
    """Resume playback"""
    check_controls()
    player = get_player_service()
    player.resume()
    return {"message": "Resumed"}


@router.post("/stop")
def stop():
    """Stop playback"""
    player = get_player_service()
    player.stop()
    return {"message": "Stopped"}




@router.get("/volume")
def get_volume():
    """Get current volume"""
    player = get_player_service()
    return {"volume": player.get_volume()}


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


@router.post("/fill")
def fill_queue(db: Session = Depends(get_db)):
    """Fill an empty queue with tracks like the current one: same genre, then same artist, then random"""
    player = get_player_service()
    current = player.current_item
    # A queue holding only the current track again counts as empty
    if current and all(q.song_id == current.song_id for q in player.queue):
        player.queue.clear()
        song = db.query(Song).filter(Song.id == current.song_id).first()
        base = db.query(Song).filter(Song.source == "local", Song.id != current.song_id)
        genre_ids = [g.id for g in song.genres if len(g.name.strip()) > 1] if song else []
        options = []
        if genre_ids:
            options.append(base.filter(Song.genres.any(Genre.id.in_(genre_ids))))
        if song and song.artist_id:
            options.append(base.filter(Song.artist_id == song.artist_id))
        options.append(base)
        picks = {}
        for query in options:
            for s in query.filter(Song.id.notin_(picks)).order_by(func.random()).limit(FILL_COUNT - len(picks)):
                picks[s.id] = s
            if len(picks) >= FILL_COUNT:
                break
        for s in picks.values():
            player.add_to_queue(
                song_id=s.id,
                title=s.title,
                file_path=s.file_path,
                source=s.source,
                artist=s.artist.name if s.artist else None,
                duration=s.duration
            )
    return get_queue()


@router.delete("/queue/{position}")
def remove_from_queue(position: int, song_id: int):
    """Remove one item from the queue; song_id guards against the queue having moved on"""
    if not get_player_service().remove_from_queue(position, song_id):
        raise HTTPException(status_code=409, detail="Queue changed, try again")
    return {"message": f"Removed item at position {position}"}
