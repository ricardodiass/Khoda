import csv
import io
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.authentication.dependencies import get_current_user
from app.modules.authentication.models import User
from app.modules.reports.schemas import (
    ReportsSummaryResponse,
    StockReportEntry,
    TopProductReport,
)
from app.modules.reports.services import (
    get_reports_summary,
    get_stock_report,
    get_top_products,
)

router = APIRouter(
    prefix="/reports",
    tags=["Reports"],
)

DatabaseSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]


def require_superuser(user: CurrentUser) -> User:
    if not user.is_superuser:
        raise HTTPException(
            status_code=403,
            detail="Acesso permitido somente a administradores.",
        )

    return user


AdminUser = Annotated[User, Depends(require_superuser)]


def validate_period(
    start_date: date | None,
    end_date: date | None,
) -> None:
    if start_date is not None and end_date is not None and end_date < start_date:
        raise HTTPException(
            status_code=422,
            detail="A data final não pode ser anterior à data inicial.",
        )


@router.get(
    "/summary",
    response_model=ReportsSummaryResponse,
)
def reports_summary(
    db: DatabaseSession,
    admin: AdminUser,
    start_date: date | None = None,
    end_date: date | None = None,
):
    validate_period(start_date, end_date)

    return get_reports_summary(
        db,
        start_date=start_date,
        end_date=end_date,
    )


@router.get(
    "/top-products",
    response_model=list[TopProductReport],
)
def reports_top_products(
    db: DatabaseSession,
    admin: AdminUser,
    start_date: date | None = None,
    end_date: date | None = None,
    limit: int = Query(default=10, ge=1, le=50),
):
    validate_period(start_date, end_date)

    return get_top_products(
        db,
        start_date=start_date,
        end_date=end_date,
        limit=limit,
    )


@router.get(
    "/stock",
    response_model=list[StockReportEntry],
)
def reports_stock(
    db: DatabaseSession,
    admin: AdminUser,
    low_stock: bool | None = None,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
):
    return get_stock_report(
        db,
        low_stock=low_stock,
        offset=offset,
        limit=limit,
    )


def _safe_csv_value(value: object) -> object:
    if not isinstance(value, str):
        return value

    if value.lstrip(" \\t\\r\\n").startswith(("=", "+", "-", "@")):
        return "'" + value

    return value


def _build_csv_response(
    report_type: str,
    headers: list[str],
    rows: list[tuple],
) -> Response:
    output = io.StringIO(newline="")
    writer = csv.writer(
        output,
        delimiter=";",
        lineterminator="\r\n",
    )
    writer.writerow(headers)

    for row in rows:
        writer.writerow([_safe_csv_value(value) for value in row])

    return Response(
        content="\ufeff" + output.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": (f'attachment; filename="khoda-{report_type}.csv"'),
        },
    )


@router.get("/export", response_class=Response)
def export_report(
    db: DatabaseSession,
    admin: AdminUser,
    report_type: Literal["summary", "top-products", "stock"] = Query(...),
    start_date: date | None = None,
    end_date: date | None = None,
    low_stock: bool | None = None,
):
    validate_period(start_date, end_date)

    if report_type == "summary":
        summary = get_reports_summary(
            db,
            start_date=start_date,
            end_date=end_date,
        )

        rows = [
            (
                "Data inicial",
                start_date.isoformat() if start_date else "Todo o período",
            ),
            ("Data final", end_date.isoformat() if end_date else "Todo o período"),
            ("Total de pedidos", summary["total_orders"]),
            ("Pedidos pendentes", summary["pending_orders"]),
            ("Pedidos confirmados", summary["confirmed_orders"]),
            ("Pedidos em preparação", summary["processing_orders"]),
            ("Pedidos enviados", summary["shipped_orders"]),
            ("Pedidos entregues", summary["delivered_orders"]),
            ("Pedidos cancelados", summary["cancelled_orders"]),
            ("Valor dos pedidos não cancelados", summary["non_cancelled_order_value"]),
            ("Descontos não cancelados", summary["non_cancelled_discounts"]),
            ("Fretes não cancelados", summary["non_cancelled_shipping"]),
            ("Itens em pedidos não cancelados", summary["non_cancelled_items"]),
            ("Ticket médio dos pedidos não cancelados", summary["average_order_value"]),
            ("Variantes com estoque", summary["inventory"]["total_variants"]),
            ("Quantidade física", summary["inventory"]["total_quantity_on_hand"]),
            ("Quantidade reservada", summary["inventory"]["total_quantity_reserved"]),
            ("Quantidade disponível", summary["inventory"]["total_quantity_available"]),
            ("Variantes com estoque baixo", summary["inventory"]["low_stock_variants"]),
            ("Variantes sem estoque", summary["inventory"]["out_of_stock_variants"]),
        ]

        return _build_csv_response(
            "resumo",
            ["Indicador", "Valor"],
            rows,
        )

    if report_type == "top-products":
        products = get_top_products(
            db,
            start_date=start_date,
            end_date=end_date,
            limit=None,
        )

        rows = [
            (
                product["product_name"],
                product["sku"],
                product["total_quantity"],
                product["total_value"],
            )
            for product in products
        ]

        return _build_csv_response(
            "produtos-mais-vendidos",
            ["Produto", "SKU", "Quantidade vendida", "Valor dos itens"],
            rows,
        )

    if start_date is not None or end_date is not None:
        raise HTTPException(
            status_code=422,
            detail=(
                "O relatório de estoque representa a posição atual "
                "e não aceita período."
            ),
        )

    stock = get_stock_report(
        db,
        low_stock=low_stock,
        offset=0,
        limit=None,
    )

    rows = [
        (
            item["product_name"],
            item["sku"],
            item["size"],
            item["color"],
            item["quantity_on_hand"],
            item["quantity_reserved"],
            item["quantity_available"],
            item["minimum_quantity"],
            item["updated_at"].isoformat(),
        )
        for item in stock
    ]

    return _build_csv_response(
        "estoque",
        [
            "Produto",
            "SKU",
            "Tamanho",
            "Cor",
            "Estoque físico",
            "Reservado",
            "Disponível",
            "Estoque mínimo",
            "Atualizado em",
        ],
        rows,
    )
