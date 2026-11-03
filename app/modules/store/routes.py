from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.authentication.dependencies import (
    get_current_user,
    require_csrf,
)
from app.modules.authentication.models import User
from app.modules.store.models import StoreSettings
from app.modules.store.schemas import (
    StoreSettingsCreate,
    StoreSettingsResponse,
    StoreSettingsUpdate,
)

router = APIRouter(
    prefix="/store/settings",
    tags=["Store Settings"],
)

DatabaseSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
CsrfValidated = Annotated[None, Depends(require_csrf)]


@router.get(
    "",
    response_model=StoreSettingsResponse,
)
def get_store_settings(
    db: DatabaseSession,
    current_user: CurrentUser,
) -> StoreSettings:
    store = db.get(StoreSettings, 1)

    if store is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Configurações da loja não encontradas.",
        )

    return store


@router.post(
    "",
    response_model=StoreSettingsResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_store_settings(
    payload: StoreSettingsCreate,
    db: DatabaseSession,
    current_user: CurrentUser,
    csrf_validated: CsrfValidated,
) -> StoreSettings:
    store = StoreSettings(
        id=1,
        **payload.model_dump(),
    )

    db.add(store)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="As configurações da loja já foram cadastradas.",
        ) from None

    db.refresh(store)

    return store


@router.patch(
    "",
    response_model=StoreSettingsResponse,
)
def update_store_settings(
    payload: StoreSettingsUpdate,
    db: DatabaseSession,
    current_user: CurrentUser,
    csrf_validated: CsrfValidated,
) -> StoreSettings:
    store = db.get(StoreSettings, 1)

    if store is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Configurações da loja não encontradas.",
        )

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(store, field, value)

    db.commit()
    db.refresh(store)

    return store
