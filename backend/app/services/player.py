import os
import logging
import threading
import time
from typing import Optional, List, Callable
from dataclasses import dataclass, field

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
    def __init__(self):
        self._vlc = None
        self.instance = None
        self.player = None
        self.queue: List[QueueItem] = []
        self.current_item: Optional[QueueItem] = None
        self.is_playing = False
        self.volume = settings.DEFAULT_VOLUME
        self._callbacks: List[Callable] = []
        self._lock = threading.Lock()
        self._monitor_thread: Optional[threading.Thread] = None
        self._stop_monitor = False

    def _ensure_vlc(self):
        """Lazy-load VLC to allow app startup without it installed."""
        if self._vlc is not None:
            return
        try:
            # Add custom VLC path to PATH if configured (e.g. scoop installs)
            if settings.VLC_PATH and os.path.exists(settings.VLC_PATH):
                vlc_bin = os.path.join(settings.VLC_PATH, 'libvlc.dll')
                if os.path.exists(vlc_bin):
                    os.environ.setdefault('PYTHON_VLC_MODULE_PATH', settings.VLC_PATH)
                    if settings.VLC_PATH not in os.environ.get('PATH', ''):
                        os.environ['PATH'] = settings.VLC_PATH + os.pathsep + os.environ.get('PATH', '')
            import vlc
            self._vlc = vlc
            self.instance = vlc.Instance('--aout=alsa' if os.name != 'nt' else '')
            self.player = self.instance.media_player_new()
            self.player.audio_set_volume(self.volume)
            self._start_monitor()
        except Exception as exc:
            logger.warning("VLC not available: %s", exc)

    def _start_monitor(self):
        """Start a thread to monitor playback and handle queue"""
        self._stop_monitor = False
        self._monitor_thread = threading.Thread(target=self._monitor_loop, daemon=True)
        self._monitor_thread.start()

    def _monitor_loop(self):
        """Monitor playback state and advance queue"""
        while not self._stop_monitor:
            try:
                if self.is_playing and self.player.get_state() == self._vlc.State.Ended:
                    self._on_song_end()

                # Check if we should start next song
                if not self.is_playing and self.queue:
                    self._play_next_in_queue()

            except Exception as e:
                logger.error(f"Error in monitor loop: {e}")

            time.sleep(0.5)

    def _on_song_end(self):
        """Handle song ending"""
        logger.info("Song ended")
        self.is_playing = False
        self.current_item = None
        self._notify_callbacks('ended')

    def _play_next_in_queue(self):
        """Play the next song in queue"""
        self._ensure_vlc()
        if self._vlc is None:
            logger.error("Cannot play: VLC not available")
            return
        with self._lock:
            if not self.queue:
                return

            item = self.queue.pop(0)
            self.current_item = item

        try:
            if item.source == 'youtube' and item.youtube_id:
                # For YouTube, we need to get the audio URL first
                from ..services.youtube import get_youtube_service
                yt = get_youtube_service()
                audio_url = yt.get_audio_url(item.youtube_id)

                if audio_url:
                    media = self.instance.media_new(audio_url)
                else:
                    logger.error(f"Could not get audio URL for YouTube video {item.youtube_id}")
                    return
            elif item.file_path and os.path.exists(item.file_path):
                media = self.instance.media_new(item.file_path)
            else:
                logger.error(f"Cannot play song: no valid source")
                return

            self.player.set_media(media)
            result = self.player.play()

            if result == 0:
                self.is_playing = True
                logger.info(f"Now playing: {item.title}")
                self._notify_callbacks('playing', item)
            else:
                logger.error(f"Failed to start playback")
                self.is_playing = False

        except Exception as e:
            logger.error(f"Error playing song: {e}")
            self.is_playing = False

    def play_song(self, song_id: int, title: str, file_path: Optional[str] = None,
                  youtube_id: Optional[str] = None, source: str = "local",
                  artist: Optional[str] = None, duration: Optional[float] = None,
                  thumbnail: Optional[str] = None) -> bool:
        """Play a song immediately"""
        # Stop current playback
        self.stop()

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

        self.current_item = item

        self._ensure_vlc()
        if self._vlc is None:
            logger.error("Cannot play: VLC not available")
            return False

        try:
            if source == 'youtube' and youtube_id:
                from ..services.youtube import get_youtube_service
                yt = get_youtube_service()
                audio_url = yt.get_audio_url(youtube_id)

                if audio_url:
                    media = self.instance.media_new(audio_url)
                else:
                    logger.error(f"Could not get audio URL for YouTube video {youtube_id}")
                    return False
            elif file_path and os.path.exists(file_path):
                media = self.instance.media_new(file_path)
            else:
                logger.error(f"Cannot play song: no valid source")
                return False

            self.player.set_media(media)
            result = self.player.play()

            if result == 0:
                self.is_playing = True
                logger.info(f"Now playing: {title}")
                self._notify_callbacks('playing', item)
                return True
            else:
                logger.error(f"Failed to start playback")
                return False

        except Exception as e:
            logger.error(f"Error playing song: {e}")
            return False

    def add_to_queue(self, song_id: int, title: str, file_path: Optional[str] = None,
                     youtube_id: Optional[str] = None, source: str = "local",
                     artist: Optional[str] = None, duration: Optional[float] = None,
                     thumbnail: Optional[str] = None):
        """Add a song to the queue"""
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

        logger.info(f"Added to queue: {title}")
        self._notify_callbacks('queued', item)

    def pause(self):
        """Pause playback"""
        if self.is_playing and self.player:
            self.player.pause()
            self.is_playing = False
            logger.info("Playback paused")
            self._notify_callbacks('paused')

    def resume(self):
        """Resume playback"""
        if not self.is_playing and self.current_item and self.player:
            self.player.play()
            self.is_playing = True
            logger.info("Playback resumed")
            self._notify_callbacks('resumed')

    def stop(self):
        """Stop playback"""
        if self.player:
            self.player.stop()
        self.is_playing = False
        self.current_item = None
        logger.info("Playback stopped")
        self._notify_callbacks('stopped')

    def next_song(self):
        """Skip to next song"""
        self.stop()
        self._play_next_in_queue()

    def previous_song(self):
        """Go to previous song (restart current for now)"""
        if self.current_item:
            self.play_song(
                self.current_item.song_id,
                self.current_item.title,
                self.current_item.file_path,
                self.current_item.youtube_id,
                self.current_item.source,
                self.current_item.artist,
                self.current_item.duration
            )

    def set_volume(self, volume: int):
        """Set volume (0-100)"""
        volume = max(0, min(100, volume))
        self.volume = volume
        if self.player:
            self.player.audio_set_volume(volume)
        logger.info(f"Volume set to {volume}")
        self._notify_callbacks('volume', volume)

    def get_volume(self) -> int:
        """Get current volume"""
        return self.volume

    def get_progress(self) -> Optional[float]:
        """Get current playback position in seconds"""
        if self.is_playing and self.player:
            return self.player.get_time() / 1000.0
        return None

    def get_duration(self) -> Optional[float]:
        """Get current song duration in seconds"""
        if self.current_item:
            return self.current_item.duration
        return None

    def seek(self, position: float):
        """Seek to position in seconds"""
        if self.is_playing and self.player:
            self.player.set_time(int(position * 1000))

    def clear_queue(self):
        """Clear the queue"""
        with self._lock:
            self.queue.clear()
        logger.info("Queue cleared")
        self._notify_callbacks('queue_cleared')

    def remove_from_queue(self, position: int):
        """Remove item from queue by position"""
        with self._lock:
            if 0 <= position < len(self.queue):
                item = self.queue.pop(position)
                logger.info(f"Removed from queue: {item.title}")
                self._notify_callbacks('removed', item)

    def get_queue(self) -> List[QueueItem]:
        """Get current queue"""
        with self._lock:
            return self.queue.copy()

    def get_status(self) -> PlayerStatus:
        """Get current player status"""
        progress = self.get_progress()
        duration = self.get_duration()

        current_song = None
        if self.current_item:
            current_song = SongResponse(
                id=self.current_item.song_id,
                title=self.current_item.title,
                artist_name=self.current_item.artist,
                source=self.current_item.source,
                duration=self.current_item.duration,
                thumbnail=self.current_item.thumbnail
            )

        return PlayerStatus(
            is_playing=self.is_playing,
            current_song=current_song,
            volume=self.volume,
            queue_length=len(self.queue),
            progress=progress,
            duration=duration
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

    def shutdown(self):
        """Clean up resources"""
        self._stop_monitor = True
        self.stop()
        if self._monitor_thread and self._monitor_thread.is_alive():
            self._monitor_thread.join(timeout=2)


# Singleton instance
_player_service = None

def get_player_service() -> PlayerService:
    global _player_service
    if _player_service is None:
        _player_service = PlayerService()
    return _player_service
