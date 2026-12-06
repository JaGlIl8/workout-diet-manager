from dotenv import load_dotenv

load_dotenv()

from fastapi import Depends, FastAPI
from fastapi.responses import FileResponse

from auth import current_user
from goals import router as goals_router
from progress import router as progress_router
from workouts import router as workouts_router

app = FastAPI()
app.include_router(workouts_router)
app.include_router(goals_router)
app.include_router(progress_router)


@app.get("/")
def home():
    return FileResponse("index.html")


@app.get("/manifest.json")
def manifest():
    return FileResponse("manifest.json", media_type="application/manifest+json")


@app.get("/icon.svg")
def icon():
    return FileResponse("icon.svg", media_type="image/svg+xml")


@app.get("/me")
def me(user: dict = Depends(current_user)):
    return user
