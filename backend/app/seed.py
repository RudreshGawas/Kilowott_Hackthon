import asyncio
from decimal import Decimal

from sqlalchemy import select

from app.database import SessionLocal, init_db
from app.models import Communication, Customer, Order, Store


async def main() -> None:
    await init_db()
    async with SessionLocal() as db:
        if not await db.scalar(select(Store).where(Store.id == 1)):
            db.add(Store(id=1, name="Demo Store", base_url=""))
            await db.flush()

        if not await db.scalar(select(Customer).where(Customer.store_id == 1)):
            customers = [
                Customer(store_id=1, woo_customer_id=101, email="maya@example.com", name="Maya Shah", total_spent=Decimal("12450"), order_count=8, segment="VIP"),
                Customer(store_id=1, woo_customer_id=102, email="aarav@example.com", name="Aarav Mehta", total_spent=Decimal("2200"), order_count=2, segment="At Risk"),
                Customer(store_id=1, woo_customer_id=103, email="sana@example.com", name="Sana Khan", total_spent=Decimal("890"), order_count=1, segment="New"),
            ]
            db.add_all(customers)
            await db.flush()
            db.add_all([
                Order(store_id=1, woo_order_id=501, customer_id=customers[0].id, woo_status="completed", crm_status="delivered", total=Decimal("4200"), currency="INR"),
                Order(store_id=1, woo_order_id=502, customer_id=customers[1].id, woo_status="on-hold", crm_status="on_hold", total=Decimal("1100"), currency="INR"),
                Order(store_id=1, woo_order_id=503, customer_id=customers[2].id, woo_status="processing", crm_status="confirmed", total=Decimal("890"), currency="INR"),
            ])
            db.add(
                Communication(
                    store_id=1,
                    customer_id=customers[1].id,
                    channel="email",
                    subject="Update on order #502",
                    body="Hi Aarav,\n\nWe're reviewing your order #502 and will share a status update shortly.\n\nThanks,\nDemo Store",
                    status="draft",
                    created_by="agent",
                    idempotency_key="seed-demo-502",
                )
            )
            await db.commit()


if __name__ == "__main__":
    asyncio.run(main())
