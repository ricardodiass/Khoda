from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.orm import Session

import app.modules.assistant.models  # noqa: F401
import app.modules.catalog_sync.models  # noqa: F401
import app.modules.customers.models  # noqa: F401
import app.modules.inventory.models  # noqa: F401
import app.modules.orders.models  # noqa: F401
from app.core.config import settings
from app.core.database import get_db
from app.modules.assistant.routes import router as assistant_router
from app.modules.authentication.routes import router as auth_router
from app.modules.brands.routes import router as brands_router
from app.modules.categories.routes import router as categories_router
from app.modules.customers.routes import router as customers_router
from app.modules.inventory.routes import router as inventory_router
from app.modules.orders.routes import router as orders_router
from app.modules.products.routes import router as products_router
from app.modules.reports.routes import router as reports_router
from app.modules.store.routes import router as store_router
from app.modules.suppliers.routes import router as suppliers_router
from app.web.routes import router as web_router

app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    debug=settings.debug,
)

static_directory = Path(__file__).resolve().parent / "static"

app.mount(
    "/static",
    StaticFiles(directory=static_directory),
    name="static",
)

app.include_router(web_router)
app.include_router(auth_router)
app.include_router(assistant_router)
app.include_router(brands_router)
app.include_router(categories_router)
app.include_router(customers_router)
app.include_router(inventory_router)
app.include_router(orders_router)
app.include_router(store_router)
app.include_router(products_router)
app.include_router(reports_router)
app.include_router(suppliers_router)


@app.get("/health", tags=["Health"])
def health_check() -> dict[str, str]:
    return {
        "status": "ok",
        "application": settings.app_name,
    }


@app.get("/health/database", tags=["Health"])
def database_health_check(
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, str]:
    db.execute(text("SELECT 1"))

    return {
        "status": "ok",
        "database": "connected",
    }
