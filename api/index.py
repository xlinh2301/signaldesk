"""Single FastAPI entrypoint for Vercel's ``/api`` function boundary."""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from api.light.routes.crawler import router as crawler_router

app = FastAPI(title="Vercel Light Crawler API")


@app.middleware("http")
async def fallback_health_middleware(request: Request, call_next):
    if request.url.path in ("/health", "/", "/api", "/api/"):
        return JSONResponse({"status": "ok"})
    return await call_next(request)


app.include_router(crawler_router, prefix="/api/crawler", tags=["crawler"])


@app.get("/api/health")
def health() -> dict[str, str]:
    """Report only whether this function can serve requests without DB dependency."""
    return {"status": "ok"}
