from fastapi import FastAPI

from app.api import health, matches, models, predictions, quality, reference, teams
from app.api.errors import register_error_handlers

app = FastAPI(title="AI Sports Predictor API", version="0.1.0")
register_error_handlers(app)
app.include_router(health.router, prefix="/api/v1")
app.include_router(reference.router, prefix="/api/v1")
app.include_router(matches.router, prefix="/api/v1")
app.include_router(teams.router, prefix="/api/v1")
app.include_router(quality.router, prefix="/api/v1")
app.include_router(predictions.router, prefix="/api/v1")
app.include_router(models.router, prefix="/api/v1")
