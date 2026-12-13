"""Read one row per active participant in a consistent PostgreSQL snapshot."""

from sqlalchemy import text

from game import CLEAN_MIN, Player, rank_players


# Aggregate before joining so that repeated words cannot multiply daily counters.
# A date minus its position stays constant for consecutive calendar days.
SEASON = text("""
WITH days AS (
    SELECT user_id, date, coalesce(m.username, s.username) AS name,
           coalesce(m.message_count, 0) AS messages,
           coalesce(s.badwords_count, 0) AS hard,
           coalesce(s.neutral_count, 0) AS soft
    FROM daily_messages m FULL JOIN daily_swears s USING (chat_id, user_id, date)
    WHERE chat_id = :chat AND date >= :start AND date < :end
), runs AS (
    SELECT user_id, date - (row_number() OVER (PARTITION BY user_id ORDER BY date))::int AS island
    FROM days WHERE messages > 0
), streaks AS (
    SELECT user_id, max(length) AS best_streak
    FROM (SELECT user_id, count(*) AS length FROM runs GROUP BY user_id, island) r
    GROUP BY user_id
), totals AS (
    SELECT user_id, (array_agg(name ORDER BY date DESC))[1] AS username,
           sum(messages) AS message_count, sum(hard) AS swear_count,
           sum(soft) AS neutral_count, max(hard) AS daily_record,
           count(*) FILTER (WHERE messages > 0) AS active_days,
           count(*) FILTER (WHERE messages >= :minimum AND hard + soft = 0) AS clean_days
    FROM days GROUP BY user_id
), favorites AS (
    SELECT DISTINCT ON (user_id) user_id, word AS favorite_word, count(*) AS favorite_count,
           count(*) OVER (PARTITION BY user_id) AS unique_swear_count
    FROM swear_logs
    WHERE chat_id = :chat AND category = 'swear' AND timestamp >= :since AND timestamp < :until
    GROUP BY user_id, word ORDER BY user_id, count(*) DESC, word
), discoveries AS (
    SELECT user_id, count(*) AS rare_count FROM monthly_rare_word_discoveries
    WHERE chat_id = :chat AND year = :year AND month = :month GROUP BY user_id
)
SELECT totals.*, coalesce(best_streak, 0) AS best_streak, favorite_word,
       coalesce(favorite_count, 0) AS favorite_count,
       coalesce(unique_swear_count, 0) AS unique_swear_count, coalesce(rare_count, 0) AS rare_count
FROM totals LEFT JOIN favorites USING (user_id)
LEFT JOIN streaks USING (user_id) LEFT JOIN discoveries USING (user_id)
""")


async def load_players(session, chat_id, since, until):
    rows = await session.execute(
        SEASON,
        dict(
            chat=chat_id,
            start=since.date(),
            end=until.date(),
            since=since,
            until=until,
            year=since.year,
            month=since.month,
            minimum=CLEAN_MIN,
        ),
    )
    return rank_players([Player(**row) for row in rows.mappings()])
