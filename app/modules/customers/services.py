from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.modules.customers.models import Customer, CustomerAddress
from app.modules.customers.schemas import CustomerCreate, CustomerUpdate


class CustomerNotFoundError(Exception):
    pass


class CustomerConflictError(Exception):
    pass


def _ensure_unique_fields(
    db: Session,
    email: str | None,
    document_number: str | None,
    exclude_customer_id: int | None = None,
) -> None:
    if email is not None:
        statement = select(Customer.id).where(Customer.email == email)

        if exclude_customer_id is not None:
            statement = statement.where(Customer.id != exclude_customer_id)

        if db.scalar(statement) is not None:
            raise CustomerConflictError(
                "Já existe um cliente cadastrado com este e-mail."
            )

    if document_number is not None:
        statement = select(Customer.id).where(
            Customer.document_number == document_number
        )

        if exclude_customer_id is not None:
            statement = statement.where(Customer.id != exclude_customer_id)

        if db.scalar(statement) is not None:
            raise CustomerConflictError(
                "Já existe um cliente cadastrado com este documento."
            )


def list_customers(
    db: Session,
    search: str | None = None,
    is_active: bool | None = None,
    offset: int = 0,
    limit: int = 50,
) -> list[Customer]:
    statement = select(Customer).options(selectinload(Customer.addresses))

    if search and search.strip():
        pattern = f"%{search.strip()}%"
        statement = statement.where(
            or_(
                Customer.name.ilike(pattern),
                Customer.email.ilike(pattern),
                Customer.phone.ilike(pattern),
                Customer.document_number.ilike(pattern),
            )
        )

    if is_active is not None:
        statement = statement.where(Customer.is_active == is_active)

    statement = (
        statement.order_by(Customer.name, Customer.id).offset(offset).limit(limit)
    )

    return list(db.scalars(statement).all())


def get_customer(
    db: Session,
    customer_id: int,
    lock: bool = False,
) -> Customer:
    statement = (
        select(Customer)
        .options(selectinload(Customer.addresses))
        .where(Customer.id == customer_id)
    )

    if lock:
        statement = statement.with_for_update()

    customer = db.scalar(statement)

    if customer is None:
        raise CustomerNotFoundError("Cliente não encontrado.")

    return customer


def create_customer(
    db: Session,
    payload: CustomerCreate,
) -> Customer:
    default_addresses = [address for address in payload.addresses if address.is_default]

    if len(default_addresses) > 1:
        raise CustomerConflictError("Um cliente pode ter apenas um endereço padrão.")

    _ensure_unique_fields(
        db,
        email=payload.email,
        document_number=payload.document_number,
    )

    customer = Customer(
        name=payload.name,
        email=payload.email,
        phone=payload.phone,
        document_number=payload.document_number,
        addresses=[
            CustomerAddress(**address.model_dump()) for address in payload.addresses
        ],
    )

    db.add(customer)
    db.flush()

    return get_customer(db, customer.id)


def update_customer(
    db: Session,
    customer_id: int,
    payload: CustomerUpdate,
) -> Customer:
    customer = get_customer(db, customer_id, lock=True)
    values = payload.model_dump(exclude_unset=True)

    _ensure_unique_fields(
        db,
        email=values.get("email"),
        document_number=values.get("document_number"),
        exclude_customer_id=customer.id,
    )

    for field, value in values.items():
        setattr(customer, field, value)

    db.flush()

    return get_customer(db, customer.id)
