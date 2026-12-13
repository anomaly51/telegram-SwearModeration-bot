"""Telegram views for the monthly game."""

from html import escape

from aiogram.filters.callback_data import CallbackData
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from game import (
    ACTIVE_XP,
    CLEAN_MIN,
    CLEAN_XP,
    LEVELS,
    RARE_XP,
    UNIQUE_LIMIT,
    UNIQUE_XP,
    Player,
    achievements,
    season_words,
)


class GamePage(CallbackData, prefix="season"):
    owner: int
    tab: str
    year: int
    month: int


TABS = {
    "profile": "🪪 Профиль",
    "awards": "🏅 Награды",
    "rare": "💎 Коллекция",
    "top": "🏆 Лига",
}


def navigation(page: GamePage, other_month, group: bool, archive: bool):
    def button(tab, label, year, month):
        data = GamePage(owner=page.owner, tab=tab, year=year, month=month)
        return InlineKeyboardButton(text=label, callback_data=data.pack())

    tabs = [
        button(tab, ("↻ " if tab == page.tab else "") + label, page.year, page.month)
        for tab, label in TABS.items()
        if group or tab in {"profile", "awards"}
    ]
    period = "Этот месяц →" if archive else "← Прошлый месяц"
    rows = [tabs[i : i + 2] for i in range(0, len(tabs), 2)]
    rows.append([button(page.tab, period, *other_month)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def progress(value, goal, size=10):
    done = min(size, value * size // goal)
    return "▰" * done + "▱" * (size - done)


def player_status(player: Player):
    level = player.level
    base, title = LEVELS[level - 1]
    status = f"⭐ <b>Ур. {level} · {title}</b>   {player.xp} XP"
    if level < len(LEVELS):
        target = LEVELS[level][0]
        bar = progress(player.xp - base, target - base)
        status += f"\n<code>{bar}</code>   ещё {target - player.xp} XP"
    else:
        status += "\n👑 Высший уровень сезона"
    if player.rank is not None and len(player.chat_swear_counts) > 1:
        status += f"\n🏅 Место в лиге  <b>#{player.rank}</b> из {len(player.chat_swear_counts)}"
    return status


def awards_report(player: Player, group: bool):
    goals = achievements(player, group)
    earned = sum(current >= target for _, _, current, target in goals)
    lines = [f"🏅 <b>Награды сезона · {earned}/{len(goals)}</b>", player_status(player), ""]
    for name, unit, current, goal in goals:
        if current >= goal:
            lines.append(f"✅ <b>{name}</b> · {unit} {goal}/{goal}")
        else:
            lines.append(f"{name} · {unit} {current}/{goal}")
    lines.extend(
        [
            "",
            "<b>Как набрать опыт</b>",
            f"+{ACTIVE_XP} XP за день с сообщениями",
            f"+{CLEAN_XP} XP за день без ругани при {CLEAN_MIN}+ сообщениях",
            f"+{UNIQUE_XP} XP за каждый из первых {UNIQUE_LIMIT} разных матов",
        ]
    )
    if group:
        lines.append(f"+{RARE_XP} XP за каждую первую находку в чате")
    lines.append("Каждый месяц начинается новый сезон.")
    return "\n".join(lines)


def collection_report(page: GamePage, chat_id: int, discoveries, day: int, archive: bool):
    words = season_words(chat_id, page.year, page.month)
    solved = sum(word in discoveries for word in words)
    lines = [
        f"💎 <b>Коллекция чата · {solved}/{len(words)}</b>",
        f"<code>{progress(solved, len(words), len(words))}</code>",
        "",
    ]
    for word in words:
        if row := discoveries.get(word):
            name = escape(" ".join((row.username or "Игрок").split())[:40])
            lines.append(f"✅ <b>{escape(word)}</b> · {name}")
        elif archive:
            lines.append(f"▫️ {escape(word)} · не угадали")
        else:
            hint = "".join(
                letter
                if i == 0
                or (day >= 10 and i == len(word) - 1)
                or (day >= 20 and i == len(word) // 2)
                else "•"
                for i, letter in enumerate(word)
            )
            language = "EN" if word.isascii() else "RU"
            lines.append(f"🔒 {language}  <code>{hint}</code>  ({len(word)})")
    if solved == len(words):
        lines.append("\n🏆 Чат собрал всю коллекцию!")
    elif not archive:
        lines.append(
            f"\nНапиши слово в чате. Первый получит {RARE_XP} XP. "
            "10-го и 20-го числа открываются новые буквы."
        )
    return "\n".join(lines)


def league_report(players: list[Player], owner: int):
    if not players:
        return "🏆 <b>Лига чата</b>\n\nПока пусто. Напиши первое сообщение в чате."
    lines = ["🏆 <b>Лига чата · топ-10 по опыту</b>", ""]
    for index, p in enumerate(players):
        if index >= 10 and p.user_id != owner:
            continue
        if index >= 10:
            lines.append("⋯")
        name = escape(" ".join((p.username or "Игрок").split())[:40])
        badge = {1: "🥇", 2: "🥈", 3: "🥉"}.get(p.rank, f"{p.rank}.")
        you = " ← ты" if p.user_id == owner else ""
        lines.append(f"{badge} {name} · <b>{p.xp} XP</b> · ур. {p.level}{you}")
    lines.append("\nЗа что дают опыт, смотри в разделе «Награды».")
    return "\n".join(lines)
