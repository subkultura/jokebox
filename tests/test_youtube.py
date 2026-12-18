import pytest

from backend.app.services import youtube


class StopLoop(Exception):
    pass


def run_one_check(monkeypatch, connect):
    monkeypatch.setattr(youtube.socket, "create_connection", connect)
    monkeypatch.setattr(youtube.time, "sleep", lambda s: (_ for _ in ()).throw(StopLoop()))
    service = youtube.YouTubeService.__new__(youtube.YouTubeService)
    service.online = None
    with pytest.raises(StopLoop):
        service._watch_connection()
    return service


def test_offline_hides_youtube(monkeypatch):
    def fail(*args, **kwargs):
        raise OSError("no route")
    assert run_one_check(monkeypatch, fail).available is False


def test_online_offers_youtube(monkeypatch):
    class Conn:
        def close(self):
            pass
    assert run_one_check(monkeypatch, lambda *a, **k: Conn()).available is True
