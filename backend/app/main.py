"""Privacy Shield API application."""
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import router
from app.api.intelligence import router as intelligence_router
from app.core.config import Settings

app = FastAPI(title="Privacy Shield", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=[Settings().frontend_url],
                   allow_methods=["GET", "POST", "PUT"], allow_headers=["Content-Type", "X-Admin-Token"])
app.include_router(router)
app.include_router(intelligence_router)


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, exc: RequestValidationError):
    # Default validation errors can echo rejected input, including private text.
    return JSONResponse(status_code=422, content={"detail": "Invalid request."})


@app.middleware("http")
async def no_store(request: Request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response

