import asyncio
import getpass

from sqlalchemy import select

from app.database import SessionLocal, init_db
from app.models import Store, User
from app.security import hash_password


async def create_admin() -> None:
    email = input("Admin email: ").strip().lower()
    password = getpass.getpass("Admin password (minimum 12 characters): ")
    if len(password) < 12:
        raise ValueError("Admin password must contain at least 12 characters")

    await init_db()
    async with SessionLocal() as db:
        store = await db.scalar(select(Store).where(Store.id == 1))
        if not store:
            store = Store(id=1, name="Demo Store", base_url="")
            db.add(store)
            await db.flush()
        existing = await db.scalar(select(User).where(User.email == email))
        if existing:
            raise ValueError("An account already exists for that email")
        db.add(
            User(
                email=email,
                password_hash=hash_password(password),
                role="admin",
                store_id=store.id,
            )
        )
        await db.commit()
    print(f"Admin account created for {email}")


if __name__ == "__main__":
    asyncio.run(create_admin())
