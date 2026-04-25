from pydantic import BaseModel, ConfigDict
from typing import Optional, List
from datetime import datetime


# Artist schemas
class ArtistBase(BaseModel):
    name: str
    sort_name: Optional[str] = None
    cover_art: Optional[str] = None


class ArtistCreate(ArtistBase):
    pass


class ArtistResponse(ArtistBase):
    model_config = ConfigDict(from_attributes=True)
    
    id: int
    created_at: datetime
    album_count: Optional[int] = 0
    song_count: Optional[int] = 0


# Album schemas
class AlbumBase(BaseModel):
    title: str
    year: Optional[int] = None
    cover_art: Optional[str] = None


class AlbumCreate(AlbumBase):
    artist_id: int


class AlbumResponse(AlbumBase):
    model_config = ConfigDict(from_attributes=True)
    
    id: int
    artist_id: int
    artist_name: Optional[str] = None
    song_count: Optional[int] = 0
    created_at: datetime


# Genre schemas
class GenreBase(BaseModel):
    name: str


class GenreCreate(GenreBase):
    pass


class GenreResponse(GenreBase):
    model_config = ConfigDict(from_attributes=True)
    
    id: int
    song_count: Optional[int] = 0


# Song schemas
class SongBase(BaseModel):
    title: str
    track_number: Optional[int] = None
    duration: Optional[float] = None
    file_path: Optional[str] = None
    youtube_id: Optional[str] = None
    source: str = "local"


class SongCreate(SongBase):
    artist_id: Optional[int] = None
    album_id: Optional[int] = None
    genre_ids: Optional[List[int]] = None


class SongResponse(SongBase):
    model_config = ConfigDict(from_attributes=True)
    
    id: int
    artist_id: Optional[int] = None
    artist_name: Optional[str] = None
    album_id: Optional[int] = None
    album_title: Optional[str] = None
    genres: Optional[List[GenreResponse]] = None
    play_count: int = 0
    created_at: Optional[datetime] = None
    thumbnail: Optional[str] = None


# Credit schemas
class CreditResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    amount: int
    total_inserted: int
    last_updated: datetime


class CreditUpdate(BaseModel):
    amount: Optional[int] = None
    add_coins: Optional[int] = None


# Play History schemas
class PlayHistoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    id: int
    song_id: int
    song_title: Optional[str] = None
    artist_name: Optional[str] = None
    played_at: datetime
    credits_used: int
    source: str


# Queue schemas
class QueueItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    id: int
    song_id: int
    song_title: Optional[str] = None
    artist_name: Optional[str] = None
    album_title: Optional[str] = None
    position: int
    added_at: datetime


# YouTube schemas
class YouTubeSearchRequest(BaseModel):
    query: str
    max_results: Optional[int] = 10


class YouTubeVideo(BaseModel):
    video_id: str
    title: str
    artist: Optional[str] = None
    duration: Optional[float] = None
    thumbnail: Optional[str] = None


# Player control schemas
class PlayerCommand(BaseModel):
    command: str  # play, pause, stop, next, previous, volume
    value: Optional[float] = None  # For volume
    song_id: Optional[int] = None  # For play


class PlayerStatus(BaseModel):
    is_playing: bool = False
    current_song: Optional[SongResponse] = None
    volume: int = 80
    queue_length: int = 0
    credits: int = 0
    progress: Optional[float] = None  # Current position in seconds
    duration: Optional[float] = None


# Settings schemas
class SettingUpdate(BaseModel):
    key: str
    value: str


class SettingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    key: str
    value: Optional[str] = None
    updated_at: datetime
