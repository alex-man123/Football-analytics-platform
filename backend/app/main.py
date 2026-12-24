from fastapi import FastAPI

from app.api import health

app = FastAPI(title="AI Sports Predictor API", version="0.1.0")
app.include_router(health.router, prefix="/api/v1")
