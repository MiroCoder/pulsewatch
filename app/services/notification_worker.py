import asyncio
import logging

from sqlalchemy import select
from app.database import async_session
from app.models import Notification
from app.services.notifications import send_webhook, WEBHOOK_URL, WebhookDeliveryError

logger = logging.getLogger(__name__)

async def get_pending_notifications():
    async with async_session() as session:
        statement = select(Notification).where(Notification.status=="PENDING").order_by(Notification.id).limit(20)
        result = await session.execute(statement)
        notifications = result.scalars().all()

        return notifications

async def notification_worker():
    if not WEBHOOK_URL: return
    while True:
        notifications = await get_pending_notifications()

        for notification in notifications:
            payload = {
                "event": notification.event,
                "monitor_id": notification.monitor_id,
                "reason": notification.reason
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
                record = await session.get(Notification, notification.id)

                if record is not None:
                    record.status = status
                    record.attempts = attempts
                    record.error = error


                    await session.commit()

        await asyncio.sleep(5)
