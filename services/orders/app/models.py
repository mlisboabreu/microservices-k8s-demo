from datetime import datetime

from pydantic import BaseModel, Field


class OrderIn(BaseModel):
    product_id: int
    quantity: int = Field(gt=0, le=100)


class Order(BaseModel):
    id: int
    product_id: int
    product_name: str
    unit_price_cents: int
    quantity: int
    total_cents: int
    created_at: datetime
