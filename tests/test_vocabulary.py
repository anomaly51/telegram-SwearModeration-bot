import pytest

from bad_words_list import (
    CLASSIC_RARE,
    COMMON_FORMS,
    ENGLISH_SOFT,
    ENGLISH_SWEARS,
    EXACT_WORDS,
    MASKED_WORDS,
    NEUTRAL_WORDS,
    RARE_EN,
    RARE_RU,
    TRANSLITERATIONS,
)
from services import check_text_for_swears_detailed as scan


@pytest.mark.parametrize("word", ENGLISH_SWEARS + COMMON_FORMS + RARE_RU)
def test_every_new_hard_word(word):
    result = scan(word.upper())
    assert result.swear_words == [word]
    assert not result.neutral_words


@pytest.mark.parametrize("word", ENGLISH_SOFT)
def test_english_soft_only(word):
    result = scan(word.upper())
    assert result.neutral_words == [word]
    assert not result.swear_words


@pytest.mark.parametrize("alias,expected", [*MASKED_WORDS.items(), *TRANSLITERATIONS.items()])
def test_aliases_and_masks(alias, expected):
    assert scan(alias).swear_words == [expected]


@pytest.mark.parametrize("word", CLASSIC_RARE + RARE_RU + RARE_EN)
def test_rare_words_are_winnable_even_when_spelled_out(word):
    for delimiter in ("", ".", " ", "_", "\u200b"):
        result = scan(delimiter.join(word.upper()))
        assert result.swear_words == [word]
        assert not result.neutral_words


def test_word_sets_are_consistent():
    for pool in (ENGLISH_SWEARS, ENGLISH_SOFT, CLASSIC_RARE + RARE_EN + RARE_RU, COMMON_FORMS):
        assert len(set(pool)) == len(pool)
    assert set(ENGLISH_SWEARS).isdisjoint(ENGLISH_SOFT)
    assert set(EXACT_WORDS + RARE_RU + COMMON_FORMS).isdisjoint(NEUTRAL_WORDS)


@pytest.mark.parametrize(
    "message",
    [
        "Похудение, похудеть, похуже, захудалый, схуднуть, нехудо.",
        "Херсон, хулиган, подстрахуй, застрахуй, употреблять, бляшка, рубля.",
        "Ущерб от падения. Сухой сук на дереве. Член команды починил тормоза.",
        "сукно, учёба, учеба, корабля, команда, мандарины, бляшки",
        "As a class assistant I pass assessments on classic assignments.",
        "passenger Scunthorpe Essex cockpit cocktails Dickson butter pork pig",
        "https://example.org/shit t.me/fuck @shit_bot me+fuck@example.com",
        "day 1304, 1234567890. Красивый закат, а я иду домой.",
        "с ума сойти, у кого есть время? Ни пуха ни пера!",
        "apple passion grass bass analysis assistant assert assessment classic",
        "б." * 2048,
        "Цена 455 или 45$ за 45535 единиц. Счёт 4-5-5.",
    ],
)
def test_clean_contexts(message):
    result = scan(message)
    assert result.swear_count == result.neutral_count == 0


@pytest.mark.parametrize(
    "message,expected",
    [
        ("FUСK!shit, CYK@ и хyй", ["fuck", "shit", "сука", "хуй"]),
        ("х у й и я с у к а f u c k i n g", ["хуй", "сука", "fucking"]),
        ("с.у.к.а.х.у.й f.u.c.k!s.h.i.t", ["сука", "хуй", "fuck", "shit"]),
        ("6ляТь бл9ть е6ать пи3д3ц", ["блять", "блять", "ебать", "пиздец"]),
        ("5h1t $h1t b!tch sh!t a$$h0le", ["shit", "shit", "bitch", "shit", "asshole"]),
        ("ＦＵＣＫ су́ка х\u2060у\ufeffй п\u00adиздец", ["fuck", "сука", "хуй", "пиздец"]),
        ("fuuuuuck shiiiiit aSSSSHole", ["fuck", "shit", "asshole"]),
        ("пизд-ец еба-ть бля-ть", ["пиздец", "ебать", "блять"]),
        ("пи-здец, хуесос кальянщик, shit", ["пиздец", "хуесос кальянщик", "shit"]),
        ("мудаком сволочь гандонов ублюдка похудеть", ["мудаком", "гандонов", "ублюдка"]),
        ("сука, https://t.me/shit @asshole fuck", ["сука", "fuck"]),
    ],
)
def test_mixed_text_in_original_order(message, expected):
    assert scan(message).swear_words == expected
