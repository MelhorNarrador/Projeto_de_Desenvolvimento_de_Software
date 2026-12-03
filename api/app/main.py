import asyncio

from contextlib import asynccontextmanager
from typing import Literal
from uuid import UUID

import bcrypt
from fastapi import FastAPI, HTTPException, BackgroundTasks, Depends, WebSocket, WebSocketDisconnect
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from app.ai import astar
from app.auth import check_district, create_token, current_user, decode_token, require_role
from app.db import pool
from app.encryption import decrypt_incident, encrypt
from app import dispatch
from app import realtime


@asynccontextmanager
async def lifespan(app: FastAPI):
    await pool.open()
    checker = asyncio.create_task(dispatch.pending_check())
    listener = asyncio.create_task(realtime.listen())
    yield
    checker.cancel()
    listener.cancel()
    await pool.close()


app = FastAPI(title="Kairos API", lifespan=lifespan)


@app.get("/health")
async def health():
    async with pool.connection() as conn:
        await conn.execute("SELECT 1")
    return {"status": "ok"}

@app.websocket("/ws")
async def live(websocket: WebSocket, district_id: int):
    await websocket.accept()
    try:
        user = decode_token(await asyncio.wait_for(websocket.receive_text(), 10))
        check_district(user, district_id)
    except WebSocketDisconnect:
        return
    except (HTTPException, asyncio.TimeoutError):
        await websocket.close(code=1008)
        return
    realtime.clients.setdefault(district_id, set()).add(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        realtime.clients[district_id].discard(websocket)

@app.get("/districts", dependencies=[Depends(current_user)])
async def list_districts():
    async with pool.connection() as conn:
        cur = await conn.execute(
            """
            SELECT id, name
            FROM district
            ORDER BY name
            """
        )
        return await cur.fetchall()


@app.get("/units")
async def list_units(district_id: int, user: dict = Depends(current_user)):
    check_district(user, district_id)
    async with pool.connection() as conn:
        cur = await conn.execute(
            """
            SELECT id, code, type, support_level, status, latitude, longitude,
                   incident_id, user_id, updated_at
            FROM unit
            WHERE district_id = %s
            ORDER BY code
            """,
            (district_id,),
        )
        return await cur.fetchall()


@app.get("/incidents")
async def list_incidents(district_id: int, user: dict = Depends(require_role("operator", "admin"))):
    check_district(user, district_id)
    async with pool.connection() as conn:
        cur = await conn.execute(
            """
            SELECT id, latitude, longitude, address, victim_name, description,
                   severity, status, created_by, created_at
            FROM incident
            WHERE district_id = %s AND status <> 'closed'
            ORDER BY severity, created_at
            """,
            (district_id,),
        )
        return [decrypt_incident(row) for row in await cur.fetchall()]


@app.get("/incidents/{incident_id}")
async def get_incident(incident_id: int, user: dict = Depends(current_user)):
    async with pool.connection() as conn:
        cur = await conn.execute("SELECT * FROM incident WHERE id = %s", (incident_id,))
        incident = await cur.fetchone()
        if incident is None:
            raise HTTPException(status_code=404, detail="Incident not found")
        if user["role"] == "crew":
            cur = await conn.execute(
                "SELECT 1 FROM unit WHERE user_id = %s AND incident_id = %s", (user["id"], incident_id)
            )
            if await cur.fetchone() is None:
                raise HTTPException(status_code=403, detail="Not your mission")
        else:
            check_district(user, incident["district_id"])
        return decrypt_incident(incident)


class Login(BaseModel):
    email: str
    password: str


@app.post("/login")
async def login(body: Login):
    async with pool.connection() as conn:
        cur = await conn.execute(
            "SELECT id, name, password_hash, role, district_id FROM app_user WHERE email = %s AND active",
            (body.email,),
        )
        user = await cur.fetchone()
    if user is None or not bcrypt.checkpw(body.password.encode(), user["password_hash"].encode()):
        raise HTTPException(status_code=401, detail="Wrong email or password")
    return {
        "user": {"id": user["id"], "name": user["name"], "role": user["role"], "district_id": user["district_id"]},
        "access_token": create_token(user),
    }


@app.get("/me")
async def me(user: dict = Depends(current_user)):
    return user


class IncidentCreate(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    address: str | None = None
    victim_name: str | None = None
    description: str | None = None
    severity: int = Field(ge=1, le=5)
    idempotency_key: UUID


@app.post("/incidents", status_code=201)
async def create_incident(
    body: IncidentCreate, background: BackgroundTasks, user: dict = Depends(require_role("operator"))
):
    params = body.model_dump() | {
        "district_id": user["district_id"],
        "created_by": user["id"],
        "victim_name": encrypt(body.victim_name),
        "description": encrypt(body.description),
    }
    async with pool.connection() as conn:
        cur = await conn.execute(
            """
            INSERT INTO incident (district_id, created_by, latitude, longitude,
                                  address, victim_name, description, severity, idempotency_key)
            VALUES (%(district_id)s, %(created_by)s, %(latitude)s, %(longitude)s,
                    %(address)s, %(victim_name)s, %(description)s, %(severity)s, %(idempotency_key)s)
            ON CONFLICT (idempotency_key) DO NOTHING
            RETURNING *
            """,
            params,
        )
        incident = await cur.fetchone()
        if incident is None:
            cur = await conn.execute(
                "SELECT * FROM incident WHERE idempotency_key = %s AND district_id = %s",
                (body.idempotency_key, user["district_id"]),
            )
            incident = await cur.fetchone()
            if incident is None:
                raise HTTPException(status_code=409, detail="Idempotency key already used")
            return decrypt_incident(incident)

        await conn.execute(
            "INSERT INTO audit_log (user_id, action, entity, entity_id) VALUES (%s, %s, %s, %s)",
            (user["id"], "create", "incident", incident["id"]),
        )

    background.add_task(dispatch.request_dispatch, user["district_id"])
    return decrypt_incident(incident)


@app.post("/units/{unit_id}/start-shift", status_code=200)
async def start_shift(unit_id: int, background: BackgroundTasks, user: dict = Depends(require_role("crew"))):
    async with pool.connection() as conn:
        cur = await conn.execute(
        "UPDATE unit SET status = 'available', updated_at = NOW(), user_id = %s "
        "WHERE id = %s AND user_id IS NULL AND district_id = %s "
        "RETURNING *",
        (user["id"], unit_id, user["district_id"]),
        )
        shift = await cur.fetchone()
        if shift is None:
            raise HTTPException(status_code=409, detail="Unit is already assigned or does not exist")
        await conn.execute(
            "INSERT INTO audit_log (user_id, action, entity, entity_id) VALUES (%s, %s, %s, %s)",
            (user["id"], "start_shift", "unit", unit_id),
        )

    background.add_task(dispatch.request_dispatch, shift["district_id"])
    return shift


@app.post("/units/{unit_id}/end-shift")
async def end_shift(unit_id: int, user: dict = Depends(require_role("crew"))):
    async with pool.connection() as conn:
        cur = await conn.execute(
            """
            UPDATE unit SET user_id = NULL, status = 'unavailable', updated_at = now()
            WHERE id = %s AND user_id = %s AND status = 'available'
            RETURNING *
            """,
            (unit_id, user["id"]),
        )
        unit = await cur.fetchone()
        if unit is None:
            raise HTTPException(status_code=409, detail="Unit is not yours or is on a mission")

        await conn.execute(
            "INSERT INTO audit_log (user_id, action, entity, entity_id) VALUES (%s, %s, %s, %s)",
            (user["id"], "end_shift", "unit", unit_id),
        )

        return unit


class PositionUpdate(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


@app.patch("/units/{unit_id}/position")
async def update_position(unit_id: int, body: PositionUpdate, user: dict = Depends(require_role("crew"))):
    async with pool.connection() as conn:
        cur = await conn.execute(
            """
            UPDATE unit
            SET latitude = %s, longitude = %s, updated_at = now()
            WHERE id = %s AND user_id = %s
            RETURNING *
            """,
            (body.latitude, body.longitude, unit_id, user["id"]),
        )
        unit = await cur.fetchone()
        if unit is None:
            raise HTTPException(status_code=409, detail="Unit is not yours")
        return unit


class StatusChange(BaseModel):
    status: Literal["en_route", "on_scene", "available"]


PREVIOUS_STATUS = {"en_route": "assigned", "on_scene": "en_route", "available": "on_scene"}


@app.patch("/units/{unit_id}/status")
async def change_status(
    unit_id: int, body: StatusChange, background: BackgroundTasks, user: dict = Depends(require_role("crew"))
):
    params = {
        "unit_id": unit_id,
        "user_id": user["id"],
        "status": body.status,
        "previous": PREVIOUS_STATUS[body.status],
        "mission_done": body.status == "available",
    }
    async with pool.connection() as conn:
        cur = await conn.execute(
            """
            UPDATE unit
            SET status = %(status)s, updated_at = now(),
                incident_id = CASE WHEN %(mission_done)s THEN NULL ELSE incident_id END
            WHERE id = %(unit_id)s AND user_id = %(user_id)s AND status = %(previous)s
            RETURNING *
            """,
            params,
        )
        unit = await cur.fetchone()
        if unit is None:
            raise HTTPException(
                status_code=409,
                detail=f"Unit is not yours or is not '{params['previous']}'",
            )

        if body.status == "en_route":
            await conn.execute(
                "UPDATE incident SET status = 'in_progress' WHERE id = %s",
                (unit["incident_id"],),
            )
        elif body.status == "available":
            await conn.execute(
                """
                UPDATE incident SET status = 'closed'
                WHERE id = (SELECT incident_id FROM assignment WHERE unit_id = %s AND active)
                """,
                (unit_id,),
            )
            await conn.execute(
                "UPDATE assignment SET active = FALSE WHERE unit_id = %s AND active",
                (unit_id,),
            )

        await conn.execute(
            "INSERT INTO audit_log (user_id, action, entity, entity_id, details) VALUES (%s, %s, %s, %s, %s)",
            (user["id"], "change_status", "unit", unit_id, Jsonb({"status": body.status})),
        )

    if body.status == "available":
        background.add_task(dispatch.request_dispatch, unit["district_id"])
    return unit


@app.get("/units/{unit_id}/route")
async def unit_route(unit_id: int, user: dict = Depends(current_user)):
    async with pool.connection() as conn:
        cur = await conn.execute(
            """
            SELECT u.latitude, u.longitude, u.user_id, u.district_id,
                   i.latitude AS incident_lat, i.longitude AS incident_lon
            FROM unit u JOIN incident i ON i.id = u.incident_id
            WHERE u.id = %s
            """,
            (unit_id,),
        )
        row = await cur.fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Unit has no mission")
    if user["role"] == "crew":
        if row["user_id"] != user["id"]:
            raise HTTPException(status_code=403, detail="Not your unit")
    else:
        check_district(user, row["district_id"])
    seconds, route = await asyncio.to_thread(astar.travel_time, dispatch.GRAPH, (row["latitude"], row["longitude"]), (row["incident_lat"], row["incident_lon"]))
    return {"seconds": seconds, "route": route}
