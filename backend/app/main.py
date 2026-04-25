from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
import os

from .core.database import engine, Base
from .core.config import get_settings
from .api import library, player, youtube, credits, admin

settings = get_settings()

# Create database tables
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title=settings.APP_NAME,
    description="A web-browser jukebox for Raspberry Pi",
    version="0.1.0"
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Static files
frontend_dir = os.path.join(settings.BASE_DIR, "frontend")
app.mount("/static", StaticFiles(directory=frontend_dir), name="static")
app.mount("/assets", StaticFiles(directory=os.path.join(frontend_dir, "assets")), name="assets")

# Templates
templates = Jinja2Templates(directory=frontend_dir)

# Include routers
app.include_router(library.router)
app.include_router(player.router)
app.include_router(youtube.router)
app.include_router(credits.router)
app.include_router(admin.router)


@app.get("/", response_class=HTMLResponse)
async def root(request: Request):
    """Serve the main jukebox interface"""
    return templates.TemplateResponse(request, "index.html", {
        "kiosk_mode": settings.KIOSK_MODE,
        "free_play": settings.FREE_PLAY,
        "app_name": settings.APP_NAME
    })


@app.get("/admin", response_class=HTMLResponse)
async def admin_panel(request: Request):
    """Serve the admin panel"""
    return templates.TemplateResponse(request, "admin.html", {
        "app_name": settings.APP_NAME
    })


@app.get("/health")
def health_check():
    """Health check endpoint"""
    return {"status": "ok", "app": settings.APP_NAME}


@app.on_event("shutdown")
def shutdown_event():
    """Clean up on shutdown"""
    from .services.player import get_player_service
    from .services.credits import get_credit_service

    player = get_player_service()
    player.shutdown()

    credits = get_credit_service()
    credits.cleanup()
