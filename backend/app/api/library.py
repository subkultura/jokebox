from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session
from typing import List, Optional

from ..core.database import get_db
from ..models.models import Artist, Album, Song, Genre, song_genre
from ..models.schemas import (
    ArtistResponse, AlbumResponse, SongResponse, GenreResponse,
    ArtistCreate, AlbumCreate, SongCreate
)

router = APIRouter(prefix="/library", tags=["library"])


@router.get("/artists", response_model=List[ArtistResponse])
def get_artists(
    skip: int = 0,
    limit: int = 100,
    search: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """Get all artists with optional search"""
    query = db.query(Artist)

    if search:
        query = query.filter(Artist.name.ilike(f"%{search}%"))

    artists = query.order_by(Artist.sort_name).offset(skip).limit(limit).all()

    # Add counts
    result = []
    for artist in artists:
        artist_data = ArtistResponse.model_validate(artist)
        artist_data.album_count = len(artist.albums)
        artist_data.song_count = len(artist.songs)
        result.append(artist_data)

    return result


@router.get("/artists/{artist_id}", response_model=ArtistResponse)
def get_artist(artist_id: int, db: Session = Depends(get_db)):
    """Get a specific artist"""
    artist = db.query(Artist).filter(Artist.id == artist_id).first()
    if not artist:
        raise HTTPException(status_code=404, detail="Artist not found")

    artist_data = ArtistResponse.model_validate(artist)
    artist_data.album_count = len(artist.albums)
    artist_data.song_count = len(artist.songs)
    return artist_data


@router.get("/artists/{artist_id}/songs", response_model=List[SongResponse])
def get_artist_songs(
    artist_id: int,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    """Get songs by artist"""
    artist = db.query(Artist).filter(Artist.id == artist_id).first()
    if not artist:
        raise HTTPException(status_code=404, detail="Artist not found")

    songs = db.query(Song).filter(
        Song.artist_id == artist_id
    ).order_by(Song.title).offset(skip).limit(limit).all()

    return [SongResponse.model_validate(s) for s in songs]


@router.get("/artists/{artist_id}/albums", response_model=List[AlbumResponse])
def get_artist_albums(
    artist_id: int,
    db: Session = Depends(get_db)
):
    """Get albums by artist"""
    artist = db.query(Artist).filter(Artist.id == artist_id).first()
    if not artist:
        raise HTTPException(status_code=404, detail="Artist not found")

    albums = db.query(Album).filter(
        Album.artist_id == artist_id
    ).order_by(Album.year.desc()).all()

    result = []
    for album in albums:
        album_data = AlbumResponse.model_validate(album)
        album_data.song_count = len(album.songs)
        result.append(album_data)

    return result


@router.get("/albums", response_model=List[AlbumResponse])
def get_albums(
    skip: int = 0,
    limit: int = 100,
    search: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """Get all albums with optional search"""
    query = db.query(Album)

    if search:
        query = query.filter(Album.title.ilike(f"%{search}%"))

    albums = query.order_by(Album.title).offset(skip).limit(limit).all()

    result = []
    for album in albums:
        album_data = AlbumResponse.model_validate(album)
        album_data.song_count = len(album.songs)
        album_data.artist_name = album.artist.name if album.artist else None
        result.append(album_data)

    return result


@router.get("/albums/{album_id}", response_model=AlbumResponse)
def get_album(album_id: int, db: Session = Depends(get_db)):
    """Get a specific album"""
    album = db.query(Album).filter(Album.id == album_id).first()
    if not album:
        raise HTTPException(status_code=404, detail="Album not found")

    album_data = AlbumResponse.model_validate(album)
    album_data.song_count = len(album.songs)
    album_data.artist_name = album.artist.name if album.artist else None
    return album_data


@router.get("/albums/{album_id}/songs", response_model=List[SongResponse])
def get_album_songs(
    album_id: int,
    db: Session = Depends(get_db)
):
    """Get songs in an album"""
    album = db.query(Album).filter(Album.id == album_id).first()
    if not album:
        raise HTTPException(status_code=404, detail="Album not found")

    songs = db.query(Song).filter(
        Song.album_id == album_id
    ).order_by(Song.track_number, Song.title).all()

    return [SongResponse.model_validate(s) for s in songs]


@router.get("/songs", response_model=List[SongResponse])
def get_songs(
    skip: int = 0,
    limit: int = 100,
    search: Optional[str] = None,
    artist_id: Optional[int] = None,
    album_id: Optional[int] = None,
    genre_id: Optional[int] = None,
    source: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """Get songs with optional filters"""
    query = db.query(Song)

    if search:
        query = query.filter(Song.title.ilike(f"%{search}%"))

    if artist_id:
        query = query.filter(Song.artist_id == artist_id)

    if album_id:
        query = query.filter(Song.album_id == album_id)

    if genre_id:
        query = query.join(Song.genres).filter(Genre.id == genre_id)

    if source:
        query = query.filter(Song.source == source)

    songs = query.order_by(Song.title).offset(skip).limit(limit).all()

    return [SongResponse.model_validate(s) for s in songs]


@router.get("/songs/{song_id}", response_model=SongResponse)
def get_song(song_id: int, db: Session = Depends(get_db)):
    """Get a specific song"""
    song = db.query(Song).filter(Song.id == song_id).first()
    if not song:
        raise HTTPException(status_code=404, detail="Song not found")

    return SongResponse.model_validate(song)


@router.get("/genres", response_model=List[GenreResponse])
def get_genres(db: Session = Depends(get_db)):
    """Get all genres"""
    rows = (
        db.query(Genre, func.count(song_genre.c.song_id))
        .outerjoin(song_genre, song_genre.c.genre_id == Genre.id)
        .group_by(Genre.id)
        .order_by(Genre.name)
        .all()
    )

    result = []
    for genre, count in rows:
        genre_data = GenreResponse.model_validate(genre)
        genre_data.song_count = count
        result.append(genre_data)

    return result


@router.get("/genres/{genre_id}/songs", response_model=List[SongResponse])
def get_genre_songs(
    genre_id: int,
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    """Get songs in a genre"""
    genre = db.query(Genre).filter(Genre.id == genre_id).first()
    if not genre:
        raise HTTPException(status_code=404, detail="Genre not found")

    songs = genre.songs[skip:skip+limit]

    return [SongResponse.model_validate(s) for s in songs]


@router.post("/scan")
def scan_library():
    """Start a library scan in the background"""
    from ..services.music_scanner import start_background_scan

    if not start_background_scan():
        raise HTTPException(status_code=409, detail="Scan already running")
    return {"message": "Library scan started"}


@router.get("/stats")
def get_library_stats(db: Session = Depends(get_db)):
    """Get library statistics"""
    artist_count = db.query(Artist).count()
    album_count = db.query(Album).count()
    song_count = db.query(Song).count()
    genre_count = db.query(Genre).count()

    local_songs = db.query(Song).filter(Song.source == "local").count()
    youtube_songs = db.query(Song).filter(Song.source == "youtube").count()

    return {
        "artists": artist_count,
        "albums": album_count,
        "songs": song_count,
        "genres": genre_count,
        "local_songs": local_songs,
        "youtube_songs": youtube_songs
    }
