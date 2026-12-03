"""
One-off: encrypt victim_name/description of incidents created before encryption. Safe to run twice.
Usage (runs inside an API pod/container, which has the key and the DB URL):
  kubectl exec -i deploy/api -- python - < api/scripts/encrypt_existing.py
  docker compose exec -T api python - < api/scripts/encrypt_existing.py
"""

import asyncio

from cryptography.fernet import InvalidToken

from app.db import pool
from app.encryption import encrypt, fernet


def is_encrypted(text):
    try:
        fernet.decrypt(text.encode())
        return True
    except InvalidToken:
        return False


async def main():
    await pool.open()
    updated = 0
    async with pool.connection() as conn:
        cur = await conn.execute("SELECT id, victim_name, description FROM incident")
        for row in await cur.fetchall():
            changes = {
                field: encrypt(row[field])
                for field in ("victim_name", "description")
                if row[field] is not None and not is_encrypted(row[field])
            }
            if changes:
                sets = ", ".join(f"{field} = %({field})s" for field in changes)
                await conn.execute(f"UPDATE incident SET {sets} WHERE id = %(id)s", changes | {"id": row["id"]})
                updated += 1
    await pool.close()
    print(f"{updated} incidents encrypted")


asyncio.run(main())
