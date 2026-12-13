"""Monthly game rules. Scores are derived from the latest statistics, including edits."""

from dataclasses import dataclass, field
from functools import lru_cache
from hashlib import sha256
from random import Random

from bad_words_list import CLASSIC_RARE, RARE_EN, RARE_RU


def get_month_rare_words(chat_id: int, year: int, month: int) -> tuple[str, ...]:
    """Keep the original three prizes intact, including during an upgrade."""
    seed = f"{chat_id}:{year}:{month}".encode()
    randomizer = Random(int.from_bytes(sha256(seed).digest(), "big"))
    return tuple(randomizer.sample(CLASSIC_RARE, k=3))


@lru_cache(maxsize=2048)
def season_words(chat_id: int, year: int, month: int) -> tuple[str, ...]:
    def draw(pool, size):
        def key(word):
            return sha256(f"{chat_id}:{year}:{month}:{word}".encode()).digest()

        return tuple(sorted(pool, key=key)[:size])

    return get_month_rare_words(chat_id, year, month) + draw(RARE_RU, 3) + draw(RARE_EN, 2)


def rare_matches(chat_id, year, month, found_words):
    found = {word.replace("ё", "е") for word in found_words}
    return tuple(
        word for word in season_words(chat_id, year, month) if word.replace("ё", "е") in found
    )


ACTIVE_XP = 5
CLEAN_XP = 5
CLEAN_MIN = 5
UNIQUE_XP = 3
UNIQUE_LIMIT = 30
RARE_XP = 20
LEVELS = (
    (0, "Новичок"),
    (20, "Острослов"),
    (50, "Рифмоплёт"),
    (90, "Знаток"),
    (140, "Филолог"),
    (200, "Академик"),
    (280, "Мастер слова"),
    (380, "Легенда чата"),
)


@dataclass
class Player:
    user_id: int
    username: str | None = None
    swear_count: int = 0
    neutral_count: int = 0
    message_count: int = 0
    daily_record: int = 0
    active_days: int = 0
    clean_days: int = 0
    best_streak: int = 0
    unique_swear_count: int = 0
    favorite_word: str | None = None
    favorite_count: int = 0
    rare_count: int = 0
    previous_swear_count: int = 0
    chat_swear_counts: list[int] = field(default_factory=list)
    rank: int | None = None

    @property
    def xp(self):
        return (
            ACTIVE_XP * self.active_days
            + CLEAN_XP * self.clean_days
            + UNIQUE_XP * min(UNIQUE_LIMIT, self.unique_swear_count)
            + RARE_XP * self.rare_count
        )

    @property
    def level(self):
        return sum(self.xp >= threshold for threshold, _ in LEVELS)


def rank_players(players: list[Player]) -> list[Player]:
    players.sort(key=lambda p: (-p.xp, p.user_id))
    for i, player in enumerate(players):
        player.rank = i + 1 if i == 0 or player.xp != players[i - 1].xp else players[i - 1].rank
    return players


def achievements(player: Player, group: bool):
    goals = [
        ("💬 Свой в чате", "сообщений", player.message_count, 50),
        ("🗓 Завсегдатай", "активных дней", player.active_days, 10),
        ("🔥 На связи", "дней подряд", player.best_streak, 5),
        ("🕊 Дипломат", "дней без ругани", player.clean_days, 3),
        ("📚 Словарный запас", "разных матов", player.unique_swear_count, 10),
        ("🎓 Лексикограф", "разных матов", player.unique_swear_count, UNIQUE_LIMIT),
    ]
    if group:
        goals.extend(
            [
                ("💎 Первооткрыватель", "находка", player.rare_count, 1),
                ("🔮 Коллекционер", "находки", player.rare_count, 3),
            ]
        )
    return goals
