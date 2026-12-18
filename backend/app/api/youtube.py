from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List, Optional

from ..core.database import get_db
from ..core.config import get_settings
from ..models.schemas import YouTubeSearchRequest, YouTubeVideo, SongResponse, SongCreate
from ..services.youtube import get_youtube_service
from ..services.history import record_play
from .player import check_cooldown
from ..models.models import Song, Artist, Album

router = APIRouter(prefix="/youtube", tags=["youtube"])
settings = get_settings()


def require_youtube():
    """Reject YouTube requests when it's disabled or the internet is down"""
    if not get_youtube_service().available:
        raise HTTPException(status_code=503, detail="YouTube is not available")


@router.post("/search", response_model=List[YouTubeVideo])
def search_youtube(
    request: YouTubeSearchRequest,
    db: Session = Depends(get_db)
):
    """Search YouTube for videos"""
    require_youtube()

    yt = get_youtube_service()
    results = yt.search(request.query, max_results=request.max_results or settings.YOUTUBE_MAX_RESULTS)

    return results


@router.post("/play/{video_id}")
def play_youtube(
    video_id: str,
    db: Session = Depends(get_db)
):
    """Play a YouTube video now if nothing is playing, otherwise queue it"""
    from ..services.player import get_player_service
    if get_player_service().current_item:  # never cut off a playing song
        return queue_youtube(video_id, db)

    require_youtube()

    check_cooldown()

    # Get video info
    yt = get_youtube_service()
    info = yt.get_video_info(video_id)

    if not info:
        raise HTTPException(status_code=404, detail="Video not found")

    # Create or get song record
    song = db.query(Song).filter(Song.youtube_id == video_id).first()
    if not song:
        # Create artist
        artist_name = info.get('artist', info.get('uploader', 'Unknown Artist'))
        artist = db.query(Artist).filter(Artist.name == artist_name).first()
        if not artist:
            artist = Artist(name=artist_name, sort_name=artist_name.lower())
            db.add(artist)
            db.flush()

        # Create album
        album_title = info.get('album', 'YouTube')
        album = db.query(Album).filter(
            Album.title == album_title,
            Album.artist_id == artist.id
        ).first()
        if not album:
            album = Album(title=album_title, artist_id=artist.id)
            db.add(album)
            db.flush()

        # Create song
        song = Song(
            title=info.get('title', 'Unknown'),
            artist_id=artist.id,
            album_id=album.id,
            duration=info.get('duration'),
            youtube_id=video_id,
            source='youtube'
        )
        db.add(song)
        db.flush()

    # Play
    from ..services.player import get_player_service
    player = get_player_service()

    success = player.play_song(
        song_id=song.id,
        title=song.title,
        youtube_id=video_id,
        source='youtube',
        artist=song.artist.name if song.artist else None,
        duration=song.duration,
        thumbnail=info.get('thumbnail')
    )

    if success:
        player.mark_added()
        record_play(db, song.id, 'youtube')
        return {"message": "Playing YouTube video", "song": SongResponse.model_validate(song)}
    else:
        raise HTTPException(status_code=500, detail="Failed to start playback")


@router.post("/queue/{video_id}")
def queue_youtube(
    video_id: str,
    db: Session = Depends(get_db)
):
    """Add a YouTube video to the queue"""
    require_youtube()

    check_cooldown()

    # Get video info
    yt = get_youtube_service()
    info = yt.get_video_info(video_id)

    if not info:
        raise HTTPException(status_code=404, detail="Video not found")

    # Create or get song record
    song = db.query(Song).filter(Song.youtube_id == video_id).first()
    if not song:
        artist_name = info.get('artist', info.get('uploader', 'Unknown Artist'))
        artist = db.query(Artist).filter(Artist.name == artist_name).first()
        if not artist:
            artist = Artist(name=artist_name, sort_name=artist_name.lower())
            db.add(artist)
            db.flush()

        album_title = info.get('album', 'YouTube')
        album = db.query(Album).filter(
            Album.title == album_title,
            Album.artist_id == artist.id
        ).first()
        if not album:
            album = Album(title=album_title, artist_id=artist.id)
            db.add(album)
            db.flush()

        song = Song(
            title=info.get('title', 'Unknown'),
            artist_id=artist.id,
            album_id=album.id,
            duration=info.get('duration'),
            youtube_id=video_id,
            source='youtube'
        )
        db.add(song)
        db.flush()

    # Add to queue
    from ..services.player import get_player_service
    player = get_player_service()
    player.add_to_queue(
        song_id=song.id,
        title=song.title,
        youtube_id=video_id,
        source='youtube',
        artist=song.artist.name if song.artist else None,
        duration=song.duration
    )

    player.mark_added()
    record_play(db, song.id, 'youtube')

    return {"message": "Added to queue", "song": SongResponse.model_validate(song)}


@router.get("/info/{video_id}")
def get_video_info(video_id: str):
    """Get info about a YouTube video"""
    require_youtube()

    yt = get_youtube_service()
    info = yt.get_video_info(video_id)

    if not info:
        raise HTTPException(status_code=404, detail="Video not found")

    return {
        "video_id": video_id,
        "title": info.get('title'),
        "artist": info.get('artist', info.get('uploader')),
        "duration": info.get('duration'),
        "thumbnail": info.get('thumbnail')
    }
