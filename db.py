import logging
import os
import time

from mssql_python import connect

RETRY_DELAYS = (2, 4, 8, 15, 20)
TRANSIENT_ERRORS = ("40613", "40501", "40197", "49918", "49919", "49920", "not currently available")


def is_transient(error):
    message = str(error)
    return any(marker in message for marker in TRANSIENT_ERRORS)


def get_conn():
    for delay in RETRY_DELAYS:
        try:
            return connect(os.environ["SQL_CONNECTION_STRING"])
        except Exception as error:
            if not is_transient(error):
                raise
            logging.warning("database not ready, retrying in %s seconds", delay)
            time.sleep(delay)
    return connect(os.environ["SQL_CONNECTION_STRING"])


def get_db():
    conn = get_conn()
    try:
        yield conn
    finally:
        conn.close()
