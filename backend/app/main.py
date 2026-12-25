from fastapi import FastAPI

from app.api import health, reference
from app.api.errors import register_error_handlers

app = FastAPI(title="AI Sports Predictor API", version="0.1.0")
register_error_handlers(app)
app.include_router(health.router, prefix="/api/v1")
app.include_router(reference.router, prefix="/api/v1")
