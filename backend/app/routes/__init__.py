from app.routes.admin import router as admin_router
from app.routes.auth import router as auth_router
from app.routes.dashboard import router as dashboard_router
from app.routes.recovery_search import router as recovery_search_router
from app.routes.searches import router as searches_router

__all__ = [
    "auth_router",
    "admin_router",
    "dashboard_router",
    "recovery_search_router",
    "searches_router",
]
