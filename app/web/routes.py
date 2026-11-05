from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.modules.authentication.dependencies import SESSION_COOKIE_NAME
from app.modules.authentication.services import get_active_session

router = APIRouter(tags=["Web"])

templates = Jinja2Templates(directory=Path(__file__).resolve().parents[1] / "templates")

DatabaseSession = Annotated[Session, Depends(get_db)]


@router.get("/", response_class=HTMLResponse, include_in_schema=False)
def login_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={},
    )


@router.get(
    "/dashboard",
    response_class=HTMLResponse,
    response_model=None,
    include_in_schema=False,
)
def dashboard_page(
    request: Request,
    db: DatabaseSession,
) -> HTMLResponse | RedirectResponse:
    session_token = request.cookies.get(SESSION_COOKIE_NAME)

    user_session = get_active_session(db, session_token) if session_token else None

    if user_session is None:
        return RedirectResponse(url="/", status_code=303)

    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={"user": user_session.user},
    )


@router.get(
    "/dashboard/suppliers",
    response_class=HTMLResponse,
    response_model=None,
    include_in_schema=False,
)
def suppliers_page(
    request: Request,
    db: DatabaseSession,
) -> HTMLResponse | RedirectResponse:
    session_token = request.cookies.get(SESSION_COOKIE_NAME)

    user_session = get_active_session(db, session_token) if session_token else None

    if user_session is None:
        return RedirectResponse(url="/", status_code=303)

    if not user_session.user.is_superuser:
        raise HTTPException(
            status_code=403,
            detail="Acesso permitido somente a administradores.",
        )

    return templates.TemplateResponse(
        request=request,
        name="suppliers.html",
        context={"user": user_session.user},
    )


@router.get(
    "/dashboard/products",
    response_class=HTMLResponse,
    response_model=None,
    include_in_schema=False,
)
def products_page(
    request: Request,
    db: DatabaseSession,
) -> HTMLResponse | RedirectResponse:
    session_token = request.cookies.get(SESSION_COOKIE_NAME)

    user_session = get_active_session(db, session_token) if session_token else None

    if user_session is None:
        return RedirectResponse(url="/", status_code=303)

    if not user_session.user.is_superuser:
        raise HTTPException(
            status_code=403,
            detail="Acesso permitido somente a administradores.",
        )

    return templates.TemplateResponse(
        request=request,
        name="products.html",
        context={"user": user_session.user},
    )


@router.get(
    "/dashboard/categories",
    response_class=HTMLResponse,
    response_model=None,
    include_in_schema=False,
)
def categories_page(
    request: Request,
    db: DatabaseSession,
) -> HTMLResponse | RedirectResponse:
    session_token = request.cookies.get(SESSION_COOKIE_NAME)

    user_session = get_active_session(db, session_token) if session_token else None

    if user_session is None:
        return RedirectResponse(url="/", status_code=303)

    if not user_session.user.is_superuser:
        raise HTTPException(
            status_code=403,
            detail="Acesso permitido somente a administradores.",
        )

    return templates.TemplateResponse(
        request=request,
        name="categories.html",
        context={"user": user_session.user},
    )


@router.get(
    "/dashboard/assistant",
    response_class=HTMLResponse,
    response_model=None,
    include_in_schema=False,
)
def assistant_page(
    request: Request,
    db: DatabaseSession,
) -> HTMLResponse | RedirectResponse:
    session_token = request.cookies.get(SESSION_COOKIE_NAME)

    user_session = get_active_session(db, session_token) if session_token else None

    if user_session is None:
        return RedirectResponse(url="/", status_code=303)

    if not user_session.user.is_superuser:
        raise HTTPException(
            status_code=403,
            detail="Acesso permitido somente a administradores.",
        )

    return templates.TemplateResponse(
        request=request,
        name="assistant.html",
        context={
            "user": user_session.user,
            "assistant_ai_enabled": settings.ai_provider == "ollama",
            "assistant_provider_name": "Ollama",
        },
    )


@router.get(
    "/dashboard/inventory",
    response_class=HTMLResponse,
    response_model=None,
    include_in_schema=False,
)
def inventory_page(
    request: Request,
    db: DatabaseSession,
) -> HTMLResponse | RedirectResponse:
    session_token = request.cookies.get(SESSION_COOKIE_NAME)

    user_session = get_active_session(db, session_token) if session_token else None

    if user_session is None:
        return RedirectResponse(url="/", status_code=303)

    if not user_session.user.is_superuser:
        raise HTTPException(
            status_code=403,
            detail="Acesso permitido somente a administradores.",
        )

    return templates.TemplateResponse(
        request=request,
        name="inventory.html",
        context={"user": user_session.user},
    )


@router.get(
    "/dashboard/orders",
    response_class=HTMLResponse,
    response_model=None,
    include_in_schema=False,
)
def orders_page(
    request: Request,
    db: DatabaseSession,
) -> HTMLResponse | RedirectResponse:
    session_token = request.cookies.get(SESSION_COOKIE_NAME)
    user_session = get_active_session(db, session_token) if session_token else None

    if user_session is None:
        return RedirectResponse(url="/", status_code=303)

    if not user_session.user.is_superuser:
        raise HTTPException(
            status_code=403,
            detail="Acesso permitido somente a administradores.",
        )

    return templates.TemplateResponse(
        request=request,
        name="orders.html",
        context={"user": user_session.user},
    )


@router.get(
    "/dashboard/reports",
    response_class=HTMLResponse,
    response_model=None,
    include_in_schema=False,
)
def reports_page(
    request: Request,
    db: DatabaseSession,
) -> HTMLResponse | RedirectResponse:
    session_token = request.cookies.get(SESSION_COOKIE_NAME)

    user_session = get_active_session(db, session_token) if session_token else None

    if user_session is None:
        return RedirectResponse(url="/", status_code=303)

    if not user_session.user.is_superuser:
        raise HTTPException(
            status_code=403,
            detail="Acesso permitido somente a administradores.",
        )

    return templates.TemplateResponse(
        request=request,
        name="reports.html",
        context={"user": user_session.user},
    )
