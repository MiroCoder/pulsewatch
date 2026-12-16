import httpx
import os
import asyncio
from app.database import async_session
from app.models import Notification

WEBHOOK_URL = os.getenv("WEBHOOK_URL")


class WebhookDeliveryError(httpx.HTTPError):
    def __init__(self, attempts: int, message: str):
        super().__init__(message)
        self.attempts = attempts


async def send_webhook(url: str, payload: dict) -> int:
    async with httpx.AsyncClient(timeout=5.0) as client:
        for attempt in range(3):
            try:
                response = await client.post(url, json=payload)
                response.raise_for_status()
                return attempt + 1
            except httpx.RequestError as exc:
                if attempt == 2:
                    raise WebhookDeliveryError(
                        attempt + 1, "Webhook delivery failed"
                    ) from exc
                await asyncio.sleep(2 ** attempt)
            except httpx.HTTPStatusError as exc:
                if not 500 <= exc.response.status_code <= 599:
                    raise WebhookDeliveryError(
                        attempt + 1, "Webhook delivery failed"
                    ) from exc

                if attempt == 2:
                    raise WebhookDeliveryError(
                        attempt + 1, "Webhook delivery failed"
                    ) from exc

                await asyncio.sleep(2 ** attempt)


async def notify_incident(event: str, monitor_id: int, reason: str | None) -> None:
    if not WEBHOOK_URL:
        return

    async with async_session() as session:
        notification = Notification(
            monitor_id=monitor_id, event=event
        )
        session.add(notification)
        await session.commit()
        await session.refresh(notification)

        notification_id = notification.id

    payload = {
        "event": event,
        "monitor_id": monitor_id,
        "reason": reason
    }

    try:
        attempts = await send_webhook(WEBHOOK_URL, payload)
        status = "DELIVERED"
        error = None
    except WebhookDeliveryError as exc:
        status = "FAILED"
        error = str(exc)
        attempts = exc.attempts

    async with async_session() as session:
        notification = await session.get(Notification, notification_id)
        if notification is not None:
            notification.status = status
            notification.error = error
            notification.attempts = attempts
            await session.commit()
