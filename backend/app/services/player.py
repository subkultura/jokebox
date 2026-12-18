import os
import logging
import threading
import time
from typing import Optional, List, Callable
from dataclasses import dataclass

from ..core.config import get_settings
from ..models.schemas import SongResponse, PlayerStatus

logger = logging.getLogger(__name__)
settings = get_settings()


@dataclass
class QueueItem:
    song_id: int
    title: str
    artist: Optional[str] = None
    file_path: Optional[str] = None
    youtube_id: Optional[str] = None
    source: str = "local"
    duration: Optional[float] = None
    thumbnail: Optional[str] = None


class PlayerService:
    """Holds playback state; the kiosk browser does the actual audio output."""

    def __init__(self):
        self.queue: List[QueueItem] = []
        self.current_item: Optional[QueueItem] = None
        self.is_playing = False
        self.volume = settings.DEFAULT_VOLUME
        self.track_token = 0
        self.cooldown = settings.TRACK_COOLDOWN
        self.controls_enabled = settings.PLAYER_CONTROLS
        self._last_added: Optional[float] = None
        self._strikes = 0
        self._callbacks: List[Callable] = []
        self._lock = threading.Lock()

    def _start(self, item: Optional[QueueItem]):
        """Make item the current track (caller holds the lock)"""
        self.current_item = item
        self.is_playing = item is not None
        self.track_token += 1
        if item:
            logger.info(f"Now playing: {item.title}")
            self._notify_callbacks('playing', item)

    def _advance(self):
        """Start the next queued track, or go idle (caller holds the lock)"""
        self._start(self.queue.pop(0) if self.queue else None)

    def cooldown_remaining(self) -> int:
        """Seconds until another track may be added"""
        if not self.cooldown or self._last_added is None:
            return 0
        return max(0, int(self._last_added + self.cooldown - time.monotonic() + 0.999))

    def mark_added(self):
        """Start the cooldown after a track was played or queued"""
        self._last_added = time.monotonic()
        self._strikes = 0

    def strike(self) -> int:
        """Count a pick tried during the cooldown; every 3rd adds another cooldown"""
        self._strikes += 1
        if self._strikes % 3 == 0:
            self._last_added += self.cooldown
        return self.cooldown_remaining()

    def play_song(self, song_id: int, title: str, file_path: Optional[str] = None,
                  youtube_id: Optional[str] = None, source: str = "local",
                  artist: Optional[str] = None, duration: Optional[float] = None,
                  thumbnail: Optional[str] = None) -> bool:
        """Play a song immediately"""
        if source == 'youtube':
            if not youtube_id:
                return False
        elif not (file_path and os.path.exists(file_path)):
            logger.error(f"Cannot play song: no valid source")
            return False

        item = QueueItem(
            song_id=song_id,
            title=title,
            artist=artist,
            file_path=file_path,
            youtube_id=youtube_id,
            source=source,
            duration=duration,
            thumbnail=thumbnail
        )
        with self._lock:
            self._start(item)
        return True

    def add_to_queue(self, song_id: int, title: str, file_path: Optional[str] = None,
                     youtube_id: Optional[str] = None, source: str = "local",
                     artist: Optional[str] = None, duration: Optional[float] = None,
                     thumbnail: Optional[str] = None):
        """Add a song to the queue; starts it right away if nothing is playing"""
        item = QueueItem(
            song_id=song_id,
            title=title,
            artist=artist,
            file_path=file_path,
            youtube_id=youtube_id,
            source=source,
            duration=duration,
            thumbnail=thumbnail
        )

        with self._lock:
            self.queue.append(item)
            if self.current_item is None:
                self._advance()

        logger.info(f"Added to queue: {title}")
        self._notify_callbacks('queued', item)

    def song_ended(self, track_token: int):
        """Called by the kiosk when a track finishes or fails; stale tokens are ignored"""
        with self._lock:
            if track_token == self.track_token:
                logger.info("Song ended")
                self._notify_callbacks('ended')
                self._advance()

    def pause(self):
        """Pause playback"""
        if self.is_playing:
            self.is_playing = False
            logger.info("Playback paused")
            self._notify_callbacks('paused')

    def resume(self):
        """Resume playback"""
        if not self.is_playing and self.current_item:
            self.is_playing = True
            logger.info("Playback resumed")
            self._notify_callbacks('resumed')

    def stop(self):
        """Stop playback"""
        with self._lock:
            self._start(None)
        logger.info("Playback stopped")
        self._notify_callbacks('stopped')

    def next_song(self):
        """Skip to next song"""
        with self._lock:
            self._advance()

    def set_volume(self, volume: int):
        """Set volume (0-100)"""
        volume = max(0, min(100, volume))
        self.volume = volume
        logger.info(f"Volume set to {volume}")
        self._notify_callbacks('volume', volume)

    def get_volume(self) -> int:
        """Get current volume"""
        return self.volume

    def remove_from_queue(self, position: int, song_id: int) -> bool:
        """Remove item from queue by position, only if it is still song_id (the queue may have moved on)"""
        with self._lock:
            if 0 <= position < len(self.queue) and self.queue[position].song_id == song_id:
                item = self.queue.pop(position)
                logger.info(f"Removed from queue: {item.title}")
                self._notify_callbacks('removed', item)
                return True
        return False

    def get_queue(self) -> List[QueueItem]:
        """Get current queue"""
        with self._lock:
            return self.queue.copy()

    def get_status(self) -> PlayerStatus:
        """Get current player status"""
        item = self.current_item
        current_song = None
        stream_url = None
        if item:
            current_song = SongResponse(
                id=item.song_id,
                title=item.title,
                artist_name=item.artist,
                source=item.source,
                duration=item.duration,
                thumbnail=item.thumbnail
            )
            if item.source == 'youtube':
                stream_url = f"/player/stream/youtube/{item.youtube_id}"
            else:
                stream_url = f"/player/stream/local/{item.song_id}"

        return PlayerStatus(
            is_playing=self.is_playing,
            current_song=current_song,
            volume=self.volume,
            queue_length=len(self.queue),
            duration=item.duration if item else None,
            track_token=self.track_token,
            stream_url=stream_url,
            cooldown_remaining=self.cooldown_remaining(),
            controls_enabled=self.controls_enabled
        )

    def register_callback(self, callback: Callable):
        """Register a callback for player events"""
        self._callbacks.append(callback)

    def unregister_callback(self, callback: Callable):
        """Unregister a callback"""
        if callback in self._callbacks:
            self._callbacks.remove(callback)

    def _notify_callbacks(self, event: str, data=None):
        """Notify all registered callbacks"""
        for callback in self._callbacks:
            try:
                callback(event, data)
            except Exception as e:
                logger.error(f"Error in callback: {e}")


# Singleton instance
_player_service = None

def get_player_service() -> PlayerService:
    global _player_service
    if _player_service is None:
        _player_service = PlayerService()
    return _player_service
