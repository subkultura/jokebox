import os
import re
import socket
import threading
import time
import logging
from typing import List, Optional, Dict
import yt_dlp
from ..core.config import get_settings
from ..models.schemas import YouTubeVideo

logger = logging.getLogger(__name__)
settings = get_settings()

ONLINE_CHECK_INTERVAL = 30  # seconds between internet checks


def _convert_json_cookies_to_netscape(json_path: str) -> str:
    """Convert browser-exported JSON cookies to Netscape format for yt-dlp."""
    import json
    txt_path = os.path.splitext(json_path)[0] + '.txt'

    with open(json_path, 'r', encoding='utf-8') as f:
        cookies = json.load(f)

    lines = ['# Netscape HTTP Cookie File']
    for c in cookies:
        domain = c.get('domain', '')
        flag = 'TRUE' if not c.get('hostOnly', False) else 'FALSE'
        path = c.get('path', '/')
        secure = 'TRUE' if c.get('secure', False) else 'FALSE'
        expiration = str(int(c.get('expirationDate', 0)))
        name = c.get('name', '')
        value = c.get('value', '')
        lines.append('\t'.join([domain, flag, path, secure, expiration, name, value]))

    with open(txt_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')

    return txt_path


class YouTubeService:
    def __init__(self):
        self.online = False
        if settings.YOUTUBE_ENABLED:
            threading.Thread(target=self._watch_connection, daemon=True).start()

        self.ydl_opts = {
            'format': settings.YOUTUBE_AUDIO_QUALITY,
            'extractaudio': True,
            'audioformat': 'mp3',
            'outtmpl': os.path.join(settings.MUSIC_DIR, 'youtube', '%(title)s.%(ext)s'),
            'quiet': True,
            'no_warnings': True,
        }
        self.search_opts = {
            'quiet': True,
            'no_warnings': True,
            'extract_flat': True,
        }

        # Add cookies if configured
        if settings.YOUTUBE_COOKIES_FILE and os.path.exists(settings.YOUTUBE_COOKIES_FILE):
            cookie_file = settings.YOUTUBE_COOKIES_FILE
            if cookie_file.endswith('.json'):
                cookie_file = _convert_json_cookies_to_netscape(cookie_file)
            self.ydl_opts['cookies'] = cookie_file
            self.search_opts['cookies'] = True
            logger.info(f"Using YouTube cookies from {cookie_file}")

    def _watch_connection(self):
        """Keep self.online current so YouTube is only offered when it can be reached"""
        while True:
            try:
                socket.create_connection(("www.youtube.com", 443), timeout=3).close()
                online = True
            except OSError:
                online = False
            if online != self.online:
                logger.info(f"YouTube {'reachable' if online else 'unreachable'}")
            self.online = online
            time.sleep(ONLINE_CHECK_INTERVAL)

    @property
    def available(self) -> bool:
        """YouTube is enabled and the internet is reachable"""
        return settings.YOUTUBE_ENABLED and self.online

    def search(self, query: str, max_results: int = 10) -> List[YouTubeVideo]:
        """Search YouTube for videos"""
        if not settings.YOUTUBE_ENABLED:
            logger.warning("YouTube is disabled")
            return []

        logger.info(f"Searching YouTube for: {query}")

        try:
            search_query = f"ytsearch{max_results}:{query}"

            with yt_dlp.YoutubeDL(self.search_opts) as ydl:
                result = ydl.extract_info(search_query, download=False)

                if not result or 'entries' not in result:
                    return []

                videos = []
                for entry in result['entries']:
                    if not entry:
                        continue

                    video = YouTubeVideo(
                        video_id=entry.get('id', ''),
                        title=entry.get('title', 'Unknown'),
                        artist=self._extract_artist(entry.get('title', '')),
                        duration=entry.get('duration'),
                        thumbnail=entry.get('thumbnail')
                    )
                    videos.append(video)

                return videos

        except Exception as e:
            logger.error(f"Error searching YouTube: {e}")
            return []

    def get_video_info(self, video_id: str) -> Optional[Dict]:
        """Get detailed info about a specific video"""
        try:
            url = f"https://www.youtube.com/watch?v={video_id}"

            with yt_dlp.YoutubeDL(self.ydl_opts) as ydl:
                info = ydl.extract_info(url, download=False)
                return info

        except Exception as e:
            logger.error(f"Error getting video info: {e}")
            return None

    def get_audio_url(self, video_id: str) -> Optional[str]:
        """Get direct audio stream URL for a video"""
        try:
            url = f"https://www.youtube.com/watch?v={video_id}"

            opts = {
                'format': 'bestaudio/best',
                'quiet': True,
                'no_warnings': True,
            }

            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=False)

                # Get the best audio format
                formats = info.get('formats', [])
                audio_formats = [f for f in formats if f.get('acodec') != 'none']

                if audio_formats:
                    # Sort by quality
                    audio_formats.sort(key=lambda x: x.get('abr', 0) or 0, reverse=True)
                    return audio_formats[0]['url']

                # Fallback to any format
                if formats:
                    return formats[0]['url']

                return None

        except Exception as e:
            logger.error(f"Error getting audio URL: {e}")
            return None

    def download_audio(self, video_id: str) -> Optional[str]:
        """Download audio from YouTube video"""
        try:
            url = f"https://www.youtube.com/watch?v={video_id}"

            # Ensure youtube directory exists
            youtube_dir = os.path.join(settings.MUSIC_DIR, 'youtube')
            os.makedirs(youtube_dir, exist_ok=True)

            with yt_dlp.YoutubeDL(self.ydl_opts) as ydl:
                info = ydl.extract_info(url, download=True)
                filename = ydl.prepare_filename(info)

                # The file might have different extension after conversion
                base = os.path.splitext(filename)[0]
                for ext in ['.mp3', '.m4a', '.webm']:
                    if os.path.exists(base + ext):
                        return base + ext

                return filename if os.path.exists(filename) else None

        except Exception as e:
            logger.error(f"Error downloading audio: {e}")
            return None

    def _extract_artist(self, title: str) -> Optional[str]:
        """Try to extract artist from video title"""
        # Common patterns: "Artist - Title", "Artist | Title", "Artist: Title"
        patterns = [
            r'^(.+?)\s*[-|–]\s*.+$',
            r'^(.+?)\s*:\s*.+$',
            r'^(.+?)\s*".+"\s*$',
        ]

        for pattern in patterns:
            match = re.match(pattern, title)
            if match:
                artist = match.group(1).strip()
                # Filter out common non-artist prefixes
                if artist.lower() not in ['official', 'music', 'audio', 'lyrics', 'video']:
                    return artist

        return None


# Singleton instance
_youtube_service = None

def get_youtube_service() -> YouTubeService:
    global _youtube_service
    if _youtube_service is None:
        _youtube_service = YouTubeService()
    return _youtube_service
