from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from app.modules.inventory.schemas import InventorySummaryResponse


class ReportsSummaryResponse(BaseModel):
    start_date: date | None
    end_date: date | None

    total_orders: int
    pending_orders: int
    confirmed_orders: int
    processing_orders: int
    shipped_orders: int
    delivered_orders: int
    cancelled_orders: int

    non_cancelled_order_value: Decimal
    non_cancelled_discounts: Decimal
    non_cancelled_shipping: Decimal
    non_cancelled_items: int
    average_order_value: Decimal

    inventory: InventorySummaryResponse


class TopProductReport(BaseModel):
    product_name: str
    sku: str
    total_quantity: int
    total_value: Decimal


class StockReportEntry(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    variant_id: int
    product_name: str
    sku: str
    size: str | None
    color: str | None
    quantity_on_hand: int
    quantity_reserved: int
    quantity_available: int
    minimum_quantity: int
    updated_at: datetime
