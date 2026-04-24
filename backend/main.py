"""Compatibility entrypoint for Uvicorn.

Allows running:
    uvicorn main:app --reload
from the backend directory.
"""

from app.main import app

__all__ = ["app"]
