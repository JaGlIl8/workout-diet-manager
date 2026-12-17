def daily_limit(cursor, user_id):
    cursor.execute("SELECT ai_daily_limit FROM users WHERE id = ?", (user_id,))
    row = cursor.fetchone()
    return row[0] if row is not None else 0


def used_count(cursor, user_id, day):
    cursor.execute("SELECT used_count FROM ai_usage WHERE user_id = ? AND used_on = ?", (user_id, day))
    row = cursor.fetchone()
    return row[0] if row is not None else 0


def take_one(cursor, user_id, day, limit):
    cursor.execute(
        "IF NOT EXISTS (SELECT 1 FROM ai_usage WITH (UPDLOCK, HOLDLOCK) WHERE user_id = ? AND used_on = ?) "
        "INSERT INTO ai_usage (user_id, used_on) VALUES (?, ?)",
        (user_id, day, user_id, day),
    )
    cursor.execute(
        "UPDATE ai_usage SET used_count = used_count + 1 OUTPUT INSERTED.used_count "
        "WHERE user_id = ? AND used_on = ? AND used_count < ?",
        (user_id, day, limit),
    )
    row = cursor.fetchone()
    return row[0] if row is not None else None


def give_back(cursor, user_id, day):
    cursor.execute(
        "UPDATE ai_usage SET used_count = used_count - 1 WHERE user_id = ? AND used_on = ? AND used_count > 0",
        (user_id, day),
    )
