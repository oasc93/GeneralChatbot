from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config.settings import get_settings
from .routes import chat, health

settings = get_settings()

app = FastAPI(
    title=settings.app_title, version=settings.app_version, debug=settings.debug
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(chat.router, prefix=settings.api_v1_prefix)
app.include_router(health.router)
