from fastapi import APIRouter

from fieldline import __version__
from fieldline.config import get_settings

router = APIRouter(tags=["system"])


@router.get("/health")
def health():
    settings = get_settings()
    return {
        "product": "Fieldline",
        "version": __version__,
        "status": "ok",
        "llm": settings.llm_mode(),
        "environment": "demo",
    }
