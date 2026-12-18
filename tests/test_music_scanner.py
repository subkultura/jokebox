from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.core.database import Base
from backend.app.models.models import Song
from backend.app.services.music_scanner import MusicScanner


def test_parse_track():
    scanner = MusicScanner(music_dir=".")
    assert scanner._parse_track("3/12") == 3
    assert scanner._parse_track("B4") == 4
    assert scanner._parse_track("side") is None


def test_bad_file_does_not_stop_scan(tmp_path, monkeypatch):
    for name in ("a.mp3", "b.mp3", "c.mp3"):
        (tmp_path / name).write_bytes(b"")
    db = sessionmaker(bind=create_engine("sqlite://"))()
    Base.metadata.create_all(db.get_bind())

    scanner = MusicScanner(music_dir=str(tmp_path))
    untagged = {"title": None, "artist": None, "album": None, "year": None,
                "track_number": None, "duration": None, "genres": []}

    def fake_metadata(path):
        if path.endswith("b.mp3"):
            raise RuntimeError("broken file")
        return dict(untagged)

    monkeypatch.setattr(scanner, "_extract_metadata", fake_metadata)
    monkeypatch.setattr(scanner, "_extract_cover_art", lambda *a: None)

    stats = scanner.scan_library(db)

    assert stats["added"] == 2
    songs = db.query(Song).all()
    assert sorted(s.title for s in songs) == ["a", "c"]
    assert all(s.artist.name == "Unknown Artist" for s in songs)


def test_background_scan_refuses_second_run(monkeypatch):
    import threading
    from backend.app.services import music_scanner

    release = threading.Event()
    monkeypatch.setattr(music_scanner, "scan_music_library", lambda db: release.wait(5))
    assert music_scanner.start_background_scan()
    assert not music_scanner.start_background_scan()
    release.set()
