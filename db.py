import logging
import os
import time

from mssql_python import connect

# 每次重試前等幾秒，全部加起來大約 50 秒
RETRY_DELAYS = (2, 4, 8, 15, 20)
# 資料庫還在醒來或太忙時的錯誤，等一下通常就好了
TRANSIENT_ERRORS = ("40613", "40501", "40197", "49918", "49919", "49920", "not currently available")


def is_transient(error):
    message = str(error)
    return any(marker in message for marker in TRANSIENT_ERRORS)


def get_conn():
    for delay in RETRY_DELAYS:
        try:
            return connect(os.environ["SQL_CONNECTION_STRING"])
        except Exception as error:
            # 密碼打錯這種問題，重試幾次都沒用
            if not is_transient(error):
                raise
            logging.warning("database not ready, retrying in %s seconds", delay)
            time.sleep(delay)
    # 最後再試一次，還是不行就讓錯誤丟出去
    return connect(os.environ["SQL_CONNECTION_STRING"])


def get_db():
    conn = get_conn()
    try:
        # 先把連線借給 API，等它做完才會回來執行 finally
        yield conn
    finally:
        conn.close()
