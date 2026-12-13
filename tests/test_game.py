from types import SimpleNamespace

from game import (
    LEVELS,
    Player,
    achievements,
    get_month_rare_words,
    rank_players,
    rare_matches,
    season_words,
)
from handlers.game_views import (
    GamePage,
    awards_report,
    collection_report,
    league_report,
    navigation,
    player_status,
)
from handlers.user_handler import format_profile_report


def test_monthly_draw_keeps_legacy_words_and_adds_five_slots():
    for month in range(1, 13):
        words = season_words(-100123, 2026, month)
        assert len(set(words)) == len(words) == 8
        assert words[:3] == get_month_rare_words(-100123, 2026, month)
        assert sum(w.isascii() for w in words) == 2
        assert words != season_words(-100124, 2026, month)
        assert rare_matches(-100123, 2026, month, [w.replace("ё", "е") for w in words] * 3) == words


def test_score_caps_vocabulary_and_has_no_bonus_for_spam():
    player = Player(1, active_days=2, clean_days=1, unique_swear_count=30, rare_count=1)
    assert player.xp == 125
    player.swear_count = player.message_count = 50000
    player.unique_swear_count = 999
    assert player.xp == 125
    assert player.level == 4
    assert "ещё 15 XP" in player_status(player)
    assert "Награды сезона" in awards_report(player, True)
    assert len(achievements(player, False)) == 6
    assert len(achievements(player, True)) == 8
    maximum = Player(1, active_days=31, clean_days=30, rare_count=8)
    assert maximum.level == len(LEVELS)
    assert "Высший уровень" in player_status(maximum)


def test_tied_ranks_and_personal_position_after_top_ten():
    players = rank_players([Player(i, f"<{i}>", active_days=max(1, 13 - i)) for i in range(14)])
    assert [p.rank for p in players[-3:]] == [12, 13, 13]
    board = league_report(players, 13)
    assert "&lt;13&gt;" in board and "← ты" in board
    assert "&lt;12&gt;" not in board
    assert "<13>" not in board
    profile = format_profile_report("A & B", 2026, 10, players[0])
    assert "A &amp; B" in profile and "XP" in profile
    assert "Сообщений" in profile


def test_collection_hides_unsolved_words_and_reveals_previous_month():
    page = GamePage(owner=1, year=2026, month=1, tab="rare")
    words = season_words(-1, 2026, 1)
    found = {words[0]: SimpleNamespace(username="<K>")}
    early = collection_report(page, -1, found, 1, False)
    late = collection_report(page, -1, found, 21, False)
    archive = collection_report(page, -1, found, 1, True)
    assert "1/8" in early and "&lt;K&gt;" in early
    assert late.count("•") < early.count("•")
    for word in words[1:]:
        assert word not in early and word not in late
        assert word in archive
    keys = navigation(page, (2025, 12), True, False)
    previous = GamePage.unpack(keys.inline_keyboard[-1][0].callback_data)
    assert previous.year == 2025 and previous.month == 12 and previous.owner == 1
    assert len(navigation(page, (2025, 12), False, False).inline_keyboard) == 2
