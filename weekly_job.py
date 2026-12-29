import logging
from collections import Counter

from nutrition_store import refresh_snapshot
from weeks import today_local, week_start


# 每週日凌晨幫每個人存一份這週的營養目標。now 只有測試時才會傳
def run_weekly_targets(conn, now=None):
    cursor = conn.cursor()
    cursor.execute(
        "SELECT u.id, u.timezone FROM users u "
        "JOIN user_profiles p ON p.user_id = u.id WHERE p.sex IS NOT NULL"
    )
    users = cursor.fetchall()
    results = Counter()
    for user_id, timezone in users:
        week = week_start(today_local(timezone, now))
        # 每個人分開存檔，一個人出錯不會影響其他人
        try:
            results[refresh_snapshot(cursor, user_id, week)] += 1
            conn.commit()
        except Exception:
            conn.rollback()
            results["error"] += 1
            logging.exception("weekly targets failed for user %s", user_id)
    return {"users": len(users), **results}


# 想在自己的電腦上手動跑一次時用的
if __name__ == "__main__":
    from dotenv import load_dotenv

    from db import get_conn

    load_dotenv()
    connection = get_conn()
    try:
        print(run_weekly_targets(connection))
    finally:
        connection.close()
