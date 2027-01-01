import os
import re
import logging
import threading
from pathlib import Path
from typing import List, Optional, Dict
from mutagen.mp3 import MP3
from mutagen.flac import FLAC
from mutagen.oggvorbis import OggVorbis
from mutagen.mp4 import MP4
from mutagen.wave import WAVE
from mutagen.id3 import ID3
from PIL import Image
import io

from ..core.database import SessionLocal
from ..models.models import Artist, Album, Song, Genre
from ..core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

SUPPORTED_FORMATS = {'.mp3', '.flac', '.ogg', '.m4a', '.mp4', '.wav', '.wma'}


class MusicScanner:
    def __init__(self, music_dir: str = None):
        self.music_dir = music_dir or settings.MUSIC_DIR
        self.cover_cache = {}

    def scan_library(self, db) -> Dict[str, int]:
        """Scan music directory and update database"""
        logger.info(f"Scanning music directory: {self.music_dir}")

        if not os.path.exists(self.music_dir):
            os.makedirs(self.music_dir, exist_ok=True)
            logger.info(f"Created music directory: {self.music_dir}")
            return {"added": 0, "updated": 0, "removed": 0}

        stats = {"added": 0, "updated": 0, "removed": 0}
        found_paths = set()

        for root, dirs, files in os.walk(self.music_dir):
            # Skip hidden directories
            dirs[:] = [d for d in dirs if not d.startswith('.')]

            for file in files:
                if any(file.lower().endswith(ext) for ext in SUPPORTED_FORMATS):
                    file_path = os.path.join(root, file)
                    found_paths.add(file_path)

                    try:
                        result = self._process_file(db, file_path)
                        if result == "added":
                            stats["added"] += 1
                        elif result == "updated":
                            stats["updated"] += 1
                        db.commit()  # per file: songs show up during long scans (cheap with WAL + synchronous=NORMAL)
                    except Exception as e:
                        db.rollback()  # a failed flush poisons the session for every later file
                        logger.error(f"Error processing {file_path}: {e}")

        # Remove songs that no longer exist
        removed = self._remove_missing_songs(db, found_paths)
        stats["removed"] = removed

        db.commit()
        logger.info(f"Scan complete: {stats}")
        return stats

    def _process_file(self, db, file_path: str) -> str:
        """Process a single music file. Returns 'added', 'updated', or 'existing'"""
        # Check if song already exists
        existing = db.query(Song).filter(Song.file_path == file_path).first()

        # Extract metadata
        metadata = self._extract_metadata(file_path)

        if existing:
            # Update if metadata changed
            new_title = metadata.get('title') or Path(file_path).stem
            new_duration = metadata.get('duration') or existing.duration
            new_track_number = metadata.get('track_number') or existing.track_number

            if (existing.title != new_title or
                existing.duration != new_duration or
                existing.track_number != new_track_number):
                existing.title = new_title
                existing.duration = new_duration
                existing.track_number = new_track_number
                return "updated"
            return "existing"

        # Create or get artist
        artist_name = metadata['artist'] or 'Unknown Artist'
        artist = db.query(Artist).filter(Artist.name == artist_name).first()
        if not artist:
            artist = Artist(name=artist_name, sort_name=artist_name.lower())
            db.add(artist)
            db.flush()

        # Create or get album
        album_title = metadata['album'] or 'Unknown Album'
        album = db.query(Album).filter(
            Album.title == album_title,
            Album.artist_id == artist.id
        ).first()
        if not album:
            album = Album(
                title=album_title,
                artist_id=artist.id,
                year=metadata.get('year')
            )
            db.add(album)
            db.flush()

        # Create song
        song = Song(
            title=metadata['title'] or Path(file_path).stem,
            artist_id=artist.id,
            album_id=album.id,
            track_number=metadata.get('track_number'),
            duration=metadata.get('duration'),
            file_path=file_path,
            source='local'
        )
        db.add(song)
        db.flush()

        # Handle genres
        for genre_name in metadata.get('genres', []):
            genre = db.query(Genre).filter(Genre.name == genre_name).first()
            if not genre:
                genre = Genre(name=genre_name)
                db.add(genre)
                db.flush()
            song.genres.append(genre)

        # Extract and save cover art
        self._extract_cover_art(file_path, artist, album)

        return "added"

    def _extract_metadata(self, file_path: str) -> dict:
        """Extract metadata from audio file"""
        metadata = {
            'title': None,
            'artist': None,
            'album': None,
            'year': None,
            'track_number': None,
            'duration': None,
            'genres': []
        }

        try:
            ext = Path(file_path).suffix.lower()

            if ext == '.mp3':
                audio = MP3(file_path)
                metadata['duration'] = audio.info.length
                if audio.tags:
                    metadata['title'] = self._safe_get_tag(audio.tags, 'TIT2')
                    metadata['artist'] = self._safe_get_tag(audio.tags, 'TPE1')
                    metadata['album'] = self._safe_get_tag(audio.tags, 'TALB')
                    metadata['year'] = self._safe_get_tag(audio.tags, 'TDRC') or self._safe_get_tag(audio.tags, 'TYER')
                    track = self._safe_get_tag(audio.tags, 'TRCK')
                    if track:
                        metadata['track_number'] = self._parse_track(track)
                    genre = self._safe_get_tag(audio.tags, 'TCON')
                    if genre:
                        metadata['genres'] = [g.strip() for g in str(genre).split(',')]

            elif ext == '.flac':
                audio = FLAC(file_path)
                metadata['duration'] = audio.info.length
                metadata['title'] = self._safe_get_vorbis(audio, 'title')
                metadata['artist'] = self._safe_get_vorbis(audio, 'artist')
                metadata['album'] = self._safe_get_vorbis(audio, 'album')
                metadata['year'] = self._safe_get_vorbis(audio, 'date')
                track = self._safe_get_vorbis(audio, 'tracknumber')
                if track:
                    metadata['track_number'] = self._parse_track(track)
                metadata['genres'] = audio.get('genre', [])

            elif ext == '.ogg':
                audio = OggVorbis(file_path)
                metadata['duration'] = audio.info.length
                metadata['title'] = self._safe_get_vorbis(audio, 'title')
                metadata['artist'] = self._safe_get_vorbis(audio, 'artist')
                metadata['album'] = self._safe_get_vorbis(audio, 'album')
                metadata['year'] = self._safe_get_vorbis(audio, 'date')
                track = self._safe_get_vorbis(audio, 'tracknumber')
                if track:
                    metadata['track_number'] = self._parse_track(track)
                metadata['genres'] = audio.get('genre', [])

            elif ext in ['.m4a', '.mp4']:
                audio = MP4(file_path)
                metadata['duration'] = audio.info.length
                metadata['title'] = self._safe_get_mp4(audio, '©nam')
                metadata['artist'] = self._safe_get_mp4(audio, '©ART')
                metadata['album'] = self._safe_get_mp4(audio, '©alb')
                metadata['year'] = self._safe_get_mp4(audio, '©day')
                track = self._safe_get_mp4(audio, 'trkn')
                if track and len(track) > 0:
                    metadata['track_number'] = track[0][0]
                metadata['genres'] = audio.get('©gen', [])

            elif ext == '.wav':
                audio = WAVE(file_path)
                metadata['duration'] = audio.info.length

        except Exception as e:
            logger.error(f"Error extracting metadata from {file_path}: {e}")

        # Clean up year
        if metadata['year']:
            try:
                year_str = str(metadata['year'])
                metadata['year'] = int(year_str[:4])
            except (ValueError, TypeError):
                metadata['year'] = None

        return metadata

    def _parse_track(self, track):
        """'3/12' -> 3, vinyl sides like 'B4' -> 4"""
        match = re.search(r'\d+', str(track))
        return int(match.group()) if match else None

    def _safe_get_tag(self, tags, key):
        """Safely get ID3 tag"""
        if key in tags:
            return str(tags[key])
        return None

    def _safe_get_vorbis(self, audio, key):
        """Safely get Vorbis comment"""
        values = audio.get(key, [])
        return values[0] if values else None

    def _safe_get_mp4(self, audio, key):
        """Safely get MP4 tag"""
        values = audio.get(key, [])
        return str(values[0]) if values else None

    def _extract_cover_art(self, file_path: str, artist: Artist, album: Album):
        """Extract cover art from audio file and save it"""
        try:
            ext = Path(file_path).suffix.lower()
            image_data = None

            if ext == '.mp3':
                audio = MP3(file_path)
                if audio.tags:
                    for tag in audio.tags.values():
                        if tag.FrameID == 'APIC':
                            image_data = tag.data
                            break

            elif ext == '.flac':
                audio = FLAC(file_path)
                if audio.pictures:
                    image_data = audio.pictures[0].data

            elif ext in ['.m4a', '.mp4']:
                audio = MP4(file_path)
                if 'covr' in audio:
                    image_data = bytes(audio['covr'][0])

            if image_data:
                # Save cover art
                cover_dir = os.path.join(settings.BASE_DIR, "frontend", "assets", "covers")
                os.makedirs(cover_dir, exist_ok=True)

                # Save album cover
                if not album.cover_art:
                    img = Image.open(io.BytesIO(image_data))
                    img = img.convert('RGB')
                    cover_path = os.path.join(cover_dir, f"album_{album.id}.jpg")
                    img.thumbnail((400, 400))
                    img.save(cover_path, 'JPEG', quality=85)
                    album.cover_art = f"/assets/covers/album_{album.id}.jpg"

                # Save artist cover (only if not already set)
                if not artist.cover_art:
                    img = Image.open(io.BytesIO(image_data))
                    img = img.convert('RGB')
                    cover_path = os.path.join(cover_dir, f"artist_{artist.id}.jpg")
                    img.thumbnail((400, 400))
                    img.save(cover_path, 'JPEG', quality=85)
                    artist.cover_art = f"/assets/covers/artist_{artist.id}.jpg"

        except Exception as e:
            logger.error(f"Error extracting cover art from {file_path}: {e}")

    def _remove_missing_songs(self, db, found_paths: set) -> int:
        """Remove songs from database that no longer exist on disk"""
        all_songs = db.query(Song).filter(Song.source == 'local').all()
        removed = 0

        for song in all_songs:
            if song.file_path not in found_paths:
                db.delete(song)
                removed += 1

        # Clean up orphaned artists and albums
        self._cleanup_orphans(db)

        return removed

    def _cleanup_orphans(self, db):
        """Remove artists and albums with no songs"""
        # Remove albums with no songs
        albums = db.query(Album).all()
        for album in albums:
            if not album.songs:
                db.delete(album)

        # Remove artists with no songs
        artists = db.query(Artist).all()
        for artist in artists:
            if not artist.songs:
                db.delete(artist)


def scan_music_library(db):
    """Convenience function to scan the music library"""
    scanner = MusicScanner()
    return scanner.scan_library(db)


_scan_lock = threading.Lock()


def start_background_scan() -> bool:
    """Start a library scan in a background thread; False if one is already running"""
    if not _scan_lock.acquire(blocking=False):
        return False

    def run():
        db = SessionLocal()
        try:
            logger.info(f"Background scan finished: {scan_music_library(db)}")
        except Exception:
            logger.exception("Background scan failed")
        finally:
            db.close()
            _scan_lock.release()

    threading.Thread(target=run, daemon=True).start()
    return True
