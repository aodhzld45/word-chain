from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.core.config import STATIC_DIR
from app.routes.http import router as http_router
from app.routes.ws import router as ws_router

app = FastAPI()

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

app.include_router(http_router)
app.include_router(ws_router)
