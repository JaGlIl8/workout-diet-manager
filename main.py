from dotenv import load_dotenv

# 要最先執行，後面才讀得到 .env 裡的設定
load_dotenv()

import hashlib
from pathlib import Path

from fastapi import Depends, FastAPI
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

import ai_quota
from auth import current_user, running_on_azure
from db import get_db
from goals import router as goals_router
from meals import router as meals_router
from nutrition import router as nutrition_router
from progress import router as progress_router
from week import router as week_router
from weeks import today_local
from workouts import router as workouts_router

BASE_DIR = Path(__file__).parent
STATIC_DIR = BASE_DIR / "static"

# /docs 只在本機開，正式網站不公開 API 清單
DOCS_ENABLED = not running_on_azure()

app = FastAPI(
    docs_url="/docs" if DOCS_ENABLED else None,
    redoc_url="/redoc" if DOCS_ENABLED else None,
    openapi_url="/openapi.json" if DOCS_ENABLED else None,
)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
app.include_router(week_router)
app.include_router(workouts_router)
app.include_router(goals_router)
app.include_router(progress_router)
app.include_router(nutrition_router)
app.include_router(meals_router)


# 檔案內容變了，網址的 ?v= 就會變，瀏覽器才不會繼續用舊的快取
def file_version(name):
    return hashlib.md5((STATIC_DIR / name).read_bytes()).hexdigest()[:8]


def page(name):
    html = (BASE_DIR / name).read_text(encoding="utf-8")
    html = html.replace("__APP_JS_VERSION__", file_version("app.js"))
    html = html.replace("__STYLE_CSS_VERSION__", file_version("style.css"))
    return HTMLResponse(html, headers={"Cache-Control": "no-cache"})


@app.get("/", response_class=HTMLResponse)
def home():
    return page("index.html")


@app.get("/privacy", response_class=HTMLResponse)
def privacy():
    return page("privacy.html")


@app.get("/manifest.json")
def manifest():
    return FileResponse(BASE_DIR / "manifest.json", media_type="application/manifest+json")


@app.get("/icon.svg")
def icon():
    return FileResponse(BASE_DIR / "icon.svg", media_type="image/svg+xml")


@app.get("/me")
def me(user: dict = Depends(current_user), conn=Depends(get_db)):
    cursor = conn.cursor()
    today = today_local(user["timezone"])
    ai = {
        "limit": ai_quota.daily_limit(cursor, user["id"]),
        "used": ai_quota.used_count(cursor, user["id"], today),
    }
    return {**user, "ai": ai}
