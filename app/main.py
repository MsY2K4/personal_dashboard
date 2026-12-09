import asyncio
import hmac
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import auth, config, models, schemas, scheduler  # noqa: F401  (models registers tables)
from .db import Base, engine
from .routers import chat, extras, resources

STATIC = Path(__file__).resolve().parent.parent / "static"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    config.check()
    Base.metadata.create_all(engine)  # creates missing tables on first start
    job = asyncio.create_task(scheduler.run_forever()) if config.SCHEDULER_ENABLED else None
    yield
    if job:
        job.cancel()


app = FastAPI(title="Personal Dashboard", lifespan=lifespan, docs_url=None, redoc_url=None,
              openapi_url=None)


@app.middleware("http")
async def security(request: Request, call_next):
    # CSRF guard: other websites cannot add a custom header to a cross-site request.
    if (request.url.path.startswith("/api/") and request.method not in ("GET", "HEAD", "OPTIONS")
            and request.url.path != "/api/cron/dispatch"
            and request.headers.get("x-requested-with") != "dashboard"):
        return JSONResponse({"detail": "Missing request header"}, status_code=403)
    response = await call_next(request)
    if request.url.path.startswith("/api/reminders") and request.method != "GET":
        scheduler.wake()
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:")
    response.headers["Cache-Control"] = "no-store" if request.url.path.startswith("/api/") else "no-cache"
    return response


# ---------- Public endpoints ----------
@app.get("/api/health")
def health():
    return {"ok": True}


@app.post("/api/login", status_code=204)
def login(payload: schemas.LoginIn, response: Response):
    auth.check_password(payload.password)
    response.set_cookie(auth.COOKIE, auth.make_token(), max_age=auth.MAX_AGE, httponly=True,
                        samesite="lax", secure=config.COOKIE_SECURE)


@app.post("/api/logout", status_code=204)
def logout(response: Response):
    response.delete_cookie(auth.COOKIE)


@app.api_route("/api/cron/dispatch", methods=["GET", "POST"])
def cron(x_cron_secret: str = Header(""), key: str = ""):
    """Ping this every minute from an external cron if your host puts the app to sleep."""
    given = (x_cron_secret or key).encode()
    if not config.CRON_SECRET or not hmac.compare_digest(given, config.CRON_SECRET.encode()):
        raise HTTPException(403, "Forbidden")
    return {"fired": scheduler.tick()}


# ---------- Private endpoints ----------
api = APIRouter(prefix="/api", dependencies=[Depends(auth.require_user)])
for r in resources.all_routers:
    api.include_router(r)
api.include_router(extras.router)
api.include_router(chat.router)
app.include_router(api)


# ---------- Frontend ----------
@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/sw.js")
def service_worker():  # served from the root so it controls the whole site
    return FileResponse(STATIC / "sw.js", media_type="application/javascript")


app.mount("/static", StaticFiles(directory=STATIC), name="static")
