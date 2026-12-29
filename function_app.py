import logging

import azure.functions as func

from db import get_conn
from weekly_job import run_weekly_targets

app = func.FunctionApp()


# 順序是 秒 分 時 日 月 星期，時間是 UTC
# 週六 16:00 UTC 就是台灣的週日 00:00
@app.timer_trigger(schedule="0 0 16 * * 6", arg_name="timer", run_on_startup=False, use_monitor=True)
def weekly_nutrition_targets(timer: func.TimerRequest) -> None:
    if timer.past_due:
        logging.warning("weekly_nutrition_targets is running late")
    conn = get_conn()
    try:
        result = run_weekly_targets(conn)
    finally:
        conn.close()
    logging.info("weekly_nutrition_targets finished: %s", result)
