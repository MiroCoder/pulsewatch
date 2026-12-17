import asyncio
import logging

from sqlalchemy import select
from app.database import async_session
from app.models import Notification
from app.services.notifications import send_webhook, WEBHOOK_URL, WebhookDeliveryError
from sqlalchemy.exc import SQLAlchemyError
from datetime import datetime, timezone, timedelta
from sqlalchemy import update
from uuid import uuid4

logger = logging.getLogger(__name__)

async def get_pending_notifications():
    claimed = []

    async with async_session() as session:
        async with session.begin():
            statement = select(Notification).where(Notification.status=="PENDING").order_by(Notification.id).limit(1).with_for_update(skip_locked=True)
            result = await session.execute(statement)
            notifications = result.scalars().all()

            for notification in notifications:
                notification.status = "PROCESSING"
                notification.processing_started_at = datetime.now(timezone.utc)
                notification.claim_token = str(uuid4())

                claimed.append({"id": notification.id,
                                "event": notification.event,
                                "monitor_id": notification.monitor_id,
                                "reason": notification.reason,
                                "claim_token": notification.claim_token
                                })
        return claimed

async def notification_worker():
    if not WEBHOOK_URL: return
    while True:
        try:
            await recover_stuck_notifications()
            
            notifications = await get_pending_notifications()


            for notification in notifications:
                payload = {
                    "event": notification["event"],
                    "monitor_id": notification["monitor_id"],
                    "reason": notification["reason"]
                }

                try:
                    attempts = await send_webhook(WEBHOOK_URL, payload)
                    status = "DELIVERED"
                    error = None
                except WebhookDeliveryError as exc:
                    status = "FAILED"
                    attempts = exc.attempts
                    error = str(exc)

                async with async_session() as session:
                    statement = update(Notification).where(
                        Notification.id == notification["id"],
                        Notification.status == "PROCESSING",
                        Notification.claim_token == notification["claim_token"]
                    ).values(
                        status = status, attempts = attempts ,error=error, processing_started_at = None, claim_token = None
                    )

                    await session.execute(statement)
                    await session.commit()

        except SQLAlchemyError:
            logger.exception("Notification worker database failure")        

        await asyncio.sleep(5)

async def recover_stuck_notifications():
    async with async_session() as session:
        cutoff = datetime.now(timezone.utc) - timedelta(minutes=5)
        statement = update(Notification).where(Notification.status == "PROCESSING", Notification.processing_started_at < cutoff).values(status = "PENDING", processing_started_at = None, claim_token = None)
        result = await session.execute(statement)

        await session.commit()