import pytest
from fastapi import HTTPException

from backend.app.api.player import check_cooldown
from backend.app.services.player import PlayerService, get_player_service


def test_queue_starts_when_idle_and_stale_end_is_ignored():
    player = PlayerService()
    player.add_to_queue(song_id=1, title="A", youtube_id="aaaaaaaaaaa", source="youtube")
    player.add_to_queue(song_id=2, title="B", youtube_id="bbbbbbbbbbb", source="youtube")
    assert player.current_item.song_id == 1
    token = player.track_token

    player.song_ended(token - 1)
    assert player.current_item.song_id == 1

    player.song_ended(token)
    assert player.current_item.song_id == 2
    player.song_ended(player.track_token)
    assert player.current_item is None and not player.is_playing


def test_cooldown():
    player = PlayerService()
    player.cooldown = 30
    assert player.cooldown_remaining() == 0
    player.mark_added()
    assert 29 <= player.cooldown_remaining() <= 30
    player.cooldown = 0
    assert player.cooldown_remaining() == 0


def test_cooldown_rules():
    player = get_player_service()
    player.stop()
    player.queue.clear()
    player.cooldown = 60
    player.mark_added()
    try:
        check_cooldown()  # idle with an empty queue: a new pick may start right away

        player.add_to_queue(song_id=1, title="A", youtube_id="aaaaaaaaaaa", source="youtube")
        remaining = []
        for _ in range(3):
            with pytest.raises(HTTPException) as exc:
                check_cooldown()
            assert exc.value.status_code == 429
            remaining.append(int(exc.value.headers["Retry-After"]))
        assert remaining[2] >= remaining[1] + 59  # every 3rd blocked try adds a minute

        player.cooldown = 0
        check_cooldown()  # timer over: queueing works while a song plays
    finally:
        player.cooldown = 0
        player.stop()


def test_remove_checks_song_id():
    player = PlayerService()
    for i in (1, 2, 3):
        player.add_to_queue(song_id=i, title=str(i), youtube_id="a" * 11, source="youtube")
    # 1 is playing; queue is [2, 3]
    assert not player.remove_from_queue(0, song_id=3)
    assert player.remove_from_queue(0, song_id=2)
    assert [q.song_id for q in player.queue] == [3]
