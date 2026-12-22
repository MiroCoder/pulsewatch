from datetime import datetime, timezone, timedelta
from pathlib import Path
from fastapi.responses import FileResponse

from fastapi import FastAPI, HTTPException, Depends, Query
from pydantic import BaseModel, HttpUrl, Field, ConfigDict, EmailStr

from app.database import engine, get_db, get_async_db, get_repeatable_db
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import Monitor, CheckResult, Incident, Notification, User
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.services.checker import check_url
from contextlib import asynccontextmanager

from app.services.incidents import process_incident, is_success
from app.services.scheduler import start_monitor, stop_monitor, running_tasks, restart_monitor, shutdown_monitors
from app.services.security import hash_password
from app.services.notification_worker import notification_worker

import httpx
import asyncio
from typing import Literal

from app.services.url_security import TRUSTED_URLS
from app.services.security import hash_password, verify_password
from app.services.tokens import create_access_token
from app.dependencies import get_current_user, get_owned_monitor

class MonitorCreate(BaseModel):
    name: str
    url: HttpUrl
    interval_seconds: int = Field(gt=0)

class MonitorReplace(BaseModel):
    name: str
    url: HttpUrl
    interval_seconds: int = Field(gt=0)
    is_active : bool

class IncidentRead(BaseModel):
    id: int
    monitor_id: int
    started_at: datetime
    resolved_at: datetime | None
    reason: str | None

    model_config = ConfigDict(from_attributes=True)

class UserRegister(BaseModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)

class UserRead(BaseModel):
    id: int
    email: EmailStr
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

class UserLogin(BaseModel):
    email: EmailStr
    password: str


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"



@asynccontextmanager
async def lifespan(app: FastAPI):
    with Session(engine) as session:
        statement = select(Monitor).where(Monitor.is_active.is_(True))
        monitors = session.scalars(statement).all()

        configs = [
            (monitor.id, str(monitor.url), monitor.interval_seconds)
            for monitor in monitors
        ]

    # Database session is closed

    # started_ids = []

    for monitor_id, url, interval_seconds in configs:
        if url not in TRUSTED_URLS:
            continue

        start_monitor(monitor_id, url, interval_seconds)
        # started_ids.append(monitor_id)



    # tasks = [running_tasks[mid] for mid in started_ids]
    #
    notify_worker = asyncio.create_task(notification_worker())
    try:
        yield
    finally:
        notify_worker.cancel()

        await asyncio.gather(notify_worker, return_exceptions=True)
        await shutdown_monitors()

    #     for monitor_id in started_ids:
    #         stop_monitor(monitor_id)
    #
    #     await asyncio.gather(*tasks, return_exceptions=True)


app = FastAPI(lifespan=lifespan)


@app.get("/", include_in_schema=False)
def dashboard():
    return FileResponse(Path(__file__).parent / "static" / "dashboard.html", media_type="text/html")


@app.get("/dashboard/trusted-urls", include_in_schema=False)
def dashboard_trusted_urls():
    return sorted(TRUSTED_URLS)


class MonitorUpdate(BaseModel):
    name: str | None = None
    url: HttpUrl | None = None
    interval_seconds: int | None = Field(default=None, gt=0)
    is_active: bool | None = None


@app.post("/monitors", status_code=201)
async def create_monitor(create: MonitorCreate, session: AsyncSession = Depends(get_async_db), user: User = Depends(get_current_user)):
    monitor = Monitor(name=create.name,
                      url=str(create.url),
                      interval_seconds=create.interval_seconds,
                      owner_id = user.id
                      )

    url = str(create.url)

    if url not in TRUSTED_URLS:
        raise HTTPException(422, detail= "URL isn't allowed for monitoring")


    session.add(monitor)
    await session.commit()
    await session.refresh(monitor)

    if monitor.is_active:
        start_monitor(monitor.id, str(monitor.url), monitor.interval_seconds)

    return monitor


@app.get("/monitors", status_code=200)
async def get_monitors(session: AsyncSession = Depends(get_async_db), user: User = Depends(get_current_user)):
    statement = select(Monitor).where(Monitor.owner_id == user.id)

    res = await session.scalars(statement)
    monitors = res.all()
    return monitors


@app.get("/monitors/{monitor_id}", status_code=200)
async def get_monitor_by_id(monitor_id: int, session: AsyncSession = Depends(get_async_db), user: User = Depends(get_current_user)):
    statement = select(Monitor).where(Monitor.id == monitor_id, Monitor.owner_id == user.id)
    monitor = await session.scalar(statement)

    if monitor is None:
        raise HTTPException(status_code=404)

    return monitor


@app.patch("/monitors/{monitor_id}", status_code=200)
async def update_monitor(update : MonitorUpdate, monitor: Monitor = Depends(get_owned_monitor), session: AsyncSession = Depends(get_async_db)):


    update_data = update.model_dump(exclude_unset=True, mode="json")

    for field, value in update_data.items():
        if value is None:
            raise HTTPException(422)


    old_config = (
        str(monitor.url),
        monitor.interval_seconds,
        monitor.is_active
    )
    for field, value in update_data.items():
        setattr(monitor, field, value)

    url = str(monitor.url)
    interval_seconds = monitor.interval_seconds
    is_active = monitor.is_active

    new_config = (
        str(monitor.url),
        monitor.interval_seconds,
        monitor.is_active

    )
    if is_active and url not in TRUSTED_URLS:
        raise HTTPException(422)

    await session.commit()

    task = running_tasks.get(monitor.id)

    task_missing = task is None or task.done()
    needs_restart = is_active and (
            old_config != new_config or task_missing
    )
    if needs_restart:
        await restart_monitor(monitor.id, url, interval_seconds)
    elif is_active == False:
        stop_monitor(monitor.id)
    await session.refresh(monitor)

    return monitor


@app.delete("/monitors/{monitor_id}", status_code=204)
async def delete_monitor(session: AsyncSession = Depends(get_async_db), monitor: Monitor = Depends(get_owned_monitor)):
    await session.delete(monitor)
    await session.commit()
    stop_monitor(monitor.id)


@app.post("/monitors/{monitor_id}/check")
async def check_monitor(monitor: Monitor = Depends(get_owned_monitor), session: AsyncSession = Depends(get_async_db)):
    if not monitor.is_active:
        raise HTTPException(409, detail="Monitor is paused")

    monitor_id = monitor.id
    url = str(monitor.url)

    await session.rollback()

    async with httpx.AsyncClient(
        timeout=5.0,
        follow_redirects=False,
        trust_env=False
    ) as client:
        res = await check_url(url, client)

    try:
        async with session.begin():
                lock_stmt = (
                    select(Monitor.id).where(Monitor.id == monitor_id).with_for_update())

                result = await session.execute(lock_stmt)
                locked_id = result.scalar_one_or_none()

                if locked_id is None:
                    raise HTTPException(404, detail="Monitor deleted")

                check_result = CheckResult(monitor_id=monitor_id,
                                           status_code=res["status_code"],
                                           latency_ms=res["latency_ms"],
                                           error=res["error"]
                                           )
                session.add(check_result)
                await session.flush()

                await process_incident(session, monitor_id)

                check_id = check_result.id
    except IntegrityError:
        raise HTTPException(status_code=409,
        detail="Could not save check due to a database conflict"
    )

    return {"monitor_id": monitor_id,
            "check_id": check_id,
            "status_code": res["status_code"],
            "latency_ms": res["latency_ms"],
            "error": res["error"]
            }


@app.get("/monitors/{monitor_id}/history")
def get_monitoring_history(
                           status_code: int | None = None,
                            limit: int = Query(default=10, ge=1, le=100),
                            offset: int = Query(default=0, ge=0),
                           session: Session = Depends(get_db),
                           monitor: Monitor = Depends(get_owned_monitor)):


    statement = select(CheckResult).where(
        CheckResult.monitor_id == monitor.id
    )

    if status_code is not None:
        statement = statement.where(CheckResult.status_code == status_code)

    statement = statement.order_by(
            CheckResult.checked_at.desc(),
            CheckResult.id.desc()).limit(limit).offset(offset)

    history = session.scalars(statement).all()

    return history


@app.get("/monitors/{monitor_id}/stats")
def get_monitor_stats(monitor: Monitor = Depends(get_owned_monitor), session: Session = Depends(get_db)):

    statement3 = select(func.count()).select_from(CheckResult).where(CheckResult.monitor_id == monitor.id)
    total_checks = session.scalar(statement3)

    statement4 = select(func.avg(CheckResult.latency_ms)).where(CheckResult.monitor_id == monitor.id)
    average_latency_ms = session.scalar(statement4)

    statement5 = select(func.count()).select_from(CheckResult).where(
        CheckResult.monitor_id == monitor.id,
        CheckResult.status_code >= 200,
        CheckResult.status_code < 300,
    )
    success = session.scalar(statement5)
    failed = total_checks - success

    if average_latency_ms is not None:
        average_latency_ms = round(average_latency_ms, 2)


    return {
        "monitor_id": monitor.id,
        "total_checks": total_checks,
        "successful_checks": success,
        "failed_checks": failed,
        "average_latency_ms": average_latency_ms
    }

@app.put("/monitors/{monitor_id}")
async def update_full_monitor(update : MonitorReplace, monitor: Monitor = Depends(get_owned_monitor), session : AsyncSession = Depends(get_async_db)):

    update_data = update.model_dump(mode="json")
    old_config = (
        str(monitor.url),
        monitor.interval_seconds,
        monitor.is_active
    )
    for field,value in update_data.items():
        setattr(monitor, field, value)

    url = str(monitor.url)
    interval_seconds = monitor.interval_seconds
    is_active = monitor.is_active

    new_config = (
        str(monitor.url),
        monitor.interval_seconds,
        monitor.is_active

    )
    if is_active and url not in TRUSTED_URLS:
        raise HTTPException(422)

    await session.commit()

    task = running_tasks.get(monitor.id)

    task_missing = task is None or task.done()
    needs_restart = is_active and (
            old_config != new_config or task_missing
    )

    if needs_restart:
        await restart_monitor(monitor.id, url, interval_seconds)
    elif is_active == False:
        stop_monitor(monitor.id)

    await session.refresh(monitor)
    return monitor

@app.get("/monitors/{monitor_id}/overview")
async def get_monitor_overview(monitor: Monitor = Depends(get_owned_monitor), session: AsyncSession = Depends(get_repeatable_db)):
    async with session.begin():

        response = await session.execute(select(func.count(CheckResult.id)).where(CheckResult.monitor_id == monitor.id))
        counts = response.scalar_one()
    return {
        "monitor_id": monitor.id,
        "name": monitor.name,
        "total_checks": counts
    }

@app.get("/monitors/{monitor_id}/incidents", response_model=list[IncidentRead])
async def get_monitor_incidents(
        monitor: Monitor = Depends(get_owned_monitor),
        status: Literal["all", "open", "resolved"] = "all",
        limit: int = Query(20, ge=1, le=100),
        offset: int = Query(0, ge=0),
        session: AsyncSession = Depends(get_async_db)
):
    statement2 = select(Incident).where(Incident.monitor_id == monitor.id)

    if status == "open":
            statement2 = statement2.where(Incident.resolved_at.is_(None))
    elif status == "resolved":
        statement2 = statement2.where(Incident.resolved_at.is_not(None))

    statement2 = statement2.order_by(Incident.started_at.desc(), Incident.id.desc()).limit(limit).offset(offset)
    result = await session.execute(statement2)
    incident = result.scalars().all()

    return incident

@app.get("/monitors/{monitor_id}/availability")
async def get_monitor_availability(monitor: Monitor = Depends(get_owned_monitor),
                                   hours: int = Query(24, ge=1, le=720),
                                   session: AsyncSession = Depends(get_async_db)):

    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)

    statement2 = select(func.count(CheckResult.id), func.count(CheckResult.id).filter(CheckResult.status_code >=200, CheckResult.status_code < 300, CheckResult.error.is_(None))).where(
        CheckResult.monitor_id == monitor.id, CheckResult.checked_at >= cutoff
    )
    result = await session.execute(statement2)
    total, successful = result.one()


    if total == 0:
        success_rate = None
    else:
        success_rate = successful / total * 100

    return {
        "monitor_id": monitor.id,
        "hours": hours,
        "total_checks": total,
        "successful_checks": successful,
        "failed_checks": (total-successful),
        "success_rate": success_rate
    }

@app.get("/monitors/{monitor_id}/downtime")
async def get_monitors_downtime(monitor: Monitor = Depends(get_owned_monitor),
                                hours : int = Query(24,ge=1,le=720) ,
                                session: AsyncSession = Depends(get_async_db)):

    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(hours=hours)

    statement2 = select(Incident).where(
        Incident.monitor_id == monitor.id,
        Incident.started_at < now,

        (
            Incident.resolved_at.is_(None)
            | (Incident.resolved_at > cutoff)
        )
    )

    result = await session.execute(statement2)
    incidents = result.scalars().all()

    downtime_seconds = 0
    longest_incident_seconds = 0

    for incident in incidents:
        start = max(incident.started_at, cutoff)
        end = min(incident.resolved_at or now, now)

        duration = (end - start).total_seconds()

        downtime_seconds += duration

        longest_incident_seconds = max(
            longest_incident_seconds, duration
        )

    return {
        "monitor_id": monitor.id,
        "hours": hours,
        "incident_count": len(incidents),
        "downtime_seconds": downtime_seconds,
        "longest_incident_seconds": longest_incident_seconds
    }


@app.get("/dashboard")
async def get_dashboard(
    session: AsyncSession = Depends(get_async_db),
    user: User = Depends(get_current_user)
):
    # Fetch user monitors
    statement = select(Monitor).where(
        Monitor.owner_id == user.id
    )
    result = await session.scalars(statement)
    monitors = result.all()

    # Calculate monitor statistics
    total_monitors = len(monitors)
    active_monitors = sum(m.is_active for m in monitors)
    paused_monitors = total_monitors - active_monitors

    # Count open incidents
    statement = (
        select(func.count(Incident.id))
        .join(Monitor, Monitor.id == Incident.monitor_id)
        .where(
            Monitor.owner_id == user.id,
            Incident.resolved_at.is_(None)
        )
    )
    open_incidents = await session.scalar(statement)

    # Rank checks by timestamp within each monitor
    monitor_ids = [monitor.id for monitor in monitors]

    statement_latest = (
        select(
            CheckResult.id,
            func.row_number().over(
                partition_by=CheckResult.monitor_id,
                order_by=[
                    CheckResult.checked_at.desc(),
                    CheckResult.id.desc()
                ]
            ).label("rn")
        )
        .where(CheckResult.monitor_id.in_(monitor_ids))
        .subquery()
    )

    # Fetch the latest check for each monitor
    statement_checks = (
        select(CheckResult)
        .join(
            statement_latest,
            CheckResult.id == statement_latest.c.id
        )
        .where(statement_latest.c.rn == 1)
    )

    result = await session.scalars(statement_checks)
    checks = result.all()

    checks_by_monitor = {
        check.monitor_id: check for check in checks
    }

    dashboard_monitors = []

    for monitor in monitors:
        latest_check = checks_by_monitor.get(monitor.id)

        if not monitor.is_active:
            status = "PAUSED"
        elif latest_check is None:
            status = "UNKNOWN"
        elif is_success(latest_check):
            status = "UP"
        else:
            status = "DOWN"

        dashboard_monitors.append({
            "id": monitor.id,
            "name": monitor.name,
            "status": status,
            "latency_ms": (
                latest_check.latency_ms if latest_check else None
            )
        })

    return {
        "total_monitors": total_monitors,
        "active_monitors": active_monitors,
        "paused_monitors": paused_monitors,
        "open_incidents": open_incidents,
        "monitors": dashboard_monitors
    }

@app.get("/incidents")
async def get_all_incidents(
    status: Literal["all", "open", "resolved"] = "all",
    limit: int = Query(20, ge=1, le=100),
    session: AsyncSession = Depends(get_async_db),
    user: User = Depends(get_current_user)
):
    statement = select(Incident, Monitor.name).join(Monitor, Incident.monitor_id == Monitor.id).where(Monitor.owner_id == user.id)


    if status == "open":
        statement = statement.where(Incident.resolved_at.is_(None))

    elif status == "resolved":
        statement = statement.where(Incident.resolved_at.is_not(None))

    statement = statement.order_by(Incident.started_at.desc(), Incident.id.desc()).limit(limit)
    result = await session.execute(statement)
    rows = result.all()

    incidents = []

    for incident, monitor_name in rows:
        incidents.append({
            "id": incident.id,
            "monitor_id": incident.monitor_id,
            "monitor_name": monitor_name,
            "reason": incident.reason,
            "started_at": incident.started_at,
            "resolved_at": incident.resolved_at,
            "status": "OPEN" if incident.resolved_at is None else "RESOLVED"
        })

    return incidents

@app.get("/notifications")
async def get_notifications(
    status: Literal["all", "pending", "delivered", "failed", "processing"] = "all",
    limit: int = Query(20, ge=1, le=100),
    session: AsyncSession = Depends(get_async_db),
    user: User = Depends(get_current_user)
):
    statement = select(Notification, Monitor.name).join(
        Monitor, Notification.monitor_id == Monitor.id
    ).where(Monitor.owner_id == user.id)

    if status != "all":
        statement = statement.where(Notification.status == status.upper())

    statement = statement.order_by(Notification.created_at.desc(), Notification.id.desc()).limit(limit)
    result = await session.execute(statement)
    rows = result.all()

    notifications = []

    for notification, monitor_name in rows:
        notifications.append({
            "id": notification.id,
            "monitor_id": notification.monitor_id,
            "monitor_name": monitor_name,
            "event": notification.event,
            "status": notification.status,
            "attempts": notification.attempts,
            "error": notification.error,
            "created_at": notification.created_at
        })

    return notifications


@app.post("/auth/register", status_code=201, response_model=UserRead)
async def register(
    data: UserRegister,
    session: AsyncSession = Depends(get_async_db)
):
    statement = select(User).where(User.email == data.email)
    user = await session.scalar(statement)

    if user is not None:
        raise HTTPException(409, detail="Email already registered")

    password_hash = await asyncio.to_thread(
        hash_password, data.password
    )

    user = User(email=data.email, password_hash= password_hash)

    try:

        session.add(user)
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(409, detail="Email already registered")
    await session.refresh(user)

    return user

@app.post("/auth/login", response_model=Token)
async def login(
    data: UserLogin,
    session: AsyncSession = Depends(get_async_db)
):
    statement = select(User).where(User.email == data.email)
    user = await session.scalar(statement)

    if user is None:
        raise HTTPException(401, "Invalid credentials")

    verify = await asyncio.to_thread(
        verify_password, data.password, user.password_hash
    )

    if not verify or not user.is_active:
        raise HTTPException(401, "Invalid credentials")

    token = create_access_token(user.id)
    return Token(access_token=token)

@app.get("/auth/me", response_model = UserRead)
def read_current_user(current_user: User = Depends(get_current_user)):
    return current_user

