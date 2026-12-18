import logging

from sqlalchemy.orm import Session

from ..models.models import PlayHistory, Song

logger = logging.getLogger(__name__)


def record_play(db: Session, song_id: int, source: str = "local"):
    """Record a song play in history"""
    db.add(PlayHistory(song_id=song_id, source=source))

    # Update play count
    song = db.query(Song).filter(Song.id == song_id).first()
    if song:
        song.play_count += 1

    db.commit()
    logger.info(f"Recorded play: song_id={song_id}, source={source}")
