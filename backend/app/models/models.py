from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, ForeignKey, Table, Text
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from ..core.database import Base


# Association table for song genres
song_genre = Table(
    'song_genre',
    Base.metadata,
    Column('song_id', Integer, ForeignKey('songs.id'), primary_key=True),
    Column('genre_id', Integer, ForeignKey('genres.id'), primary_key=True)
)


class Artist(Base):
    __tablename__ = "artists"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False, index=True)
    sort_name = Column(String(255), nullable=True)
    cover_art = Column(String(500), nullable=True)  # Path to cover art
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    albums = relationship("Album", back_populates="artist", cascade="all, delete-orphan")
    songs = relationship("Song", back_populates="artist")


class Album(Base):
    __tablename__ = "albums"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(255), nullable=False, index=True)
    artist_id = Column(Integer, ForeignKey("artists.id"), nullable=False)
    year = Column(Integer, nullable=True)
    cover_art = Column(String(500), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    artist = relationship("Artist", back_populates="albums")
    songs = relationship("Song", back_populates="album", cascade="all, delete-orphan")


class Genre(Base):
    __tablename__ = "genres"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False, unique=True, index=True)

    songs = relationship("Song", secondary=song_genre, back_populates="genres")


class Song(Base):
    __tablename__ = "songs"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(255), nullable=False, index=True)
    artist_id = Column(Integer, ForeignKey("artists.id"), nullable=True)
    album_id = Column(Integer, ForeignKey("albums.id"), nullable=True)
    track_number = Column(Integer, nullable=True)
    duration = Column(Float, nullable=True)  # Duration in seconds
    file_path = Column(String(500), nullable=True)  # Local file path
    youtube_id = Column(String(20), nullable=True, index=True)  # YouTube video ID
    thumbnail = Column(String(500), nullable=True)  # YouTube thumbnail URL
    source = Column(String(20), default="local")  # 'local' or 'youtube'
    play_count = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    artist = relationship("Artist", back_populates="songs")
    album = relationship("Album", back_populates="songs")
    genres = relationship("Genre", secondary=song_genre, back_populates="songs")


class Credit(Base):
    __tablename__ = "credits"

    id = Column(Integer, primary_key=True, index=True)
    amount = Column(Integer, default=0)  # Current credit balance
    total_inserted = Column(Integer, default=0)  # Lifetime coins inserted
    last_updated = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class PlayHistory(Base):
    __tablename__ = "play_history"

    id = Column(Integer, primary_key=True, index=True)
    song_id = Column(Integer, ForeignKey("songs.id"), nullable=False)
    played_at = Column(DateTime(timezone=True), server_default=func.now())
    credits_used = Column(Integer, default=1)
    source = Column(String(20), default="local")  # 'local' or 'youtube'

    song = relationship("Song")


class QueueItem(Base):
    __tablename__ = "queue"

    id = Column(Integer, primary_key=True, index=True)
    song_id = Column(Integer, ForeignKey("songs.id"), nullable=False)
    position = Column(Integer, nullable=False)
    added_at = Column(DateTime(timezone=True), server_default=func.now())

    song = relationship("Song")


class Setting(Base):
    __tablename__ = "settings"

    id = Column(Integer, primary_key=True, index=True)
    key = Column(String(100), unique=True, nullable=False)
    value = Column(Text, nullable=True)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
