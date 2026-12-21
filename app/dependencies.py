import jwt

from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_async_db
from app.services.tokens import decode_access_token
from sqlalchemy import select
from app.models import Monitor, User

bearer_scheme = HTTPBearer()

async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme), session: AsyncSession = Depends(get_async_db)) -> User:
    token = credentials.credentials

    try:
        payload = decode_access_token(token)
        sub = payload["sub"]
        user_id = int(sub)

    except (jwt.InvalidTokenError, ValueError):
        raise HTTPException(401, "Invalid token")

    statement = select(User).where(User.id == user_id)
    user = await session.scalar(statement)

    if user is None or not user.is_active:
        raise HTTPException(401, "Invalid token") 

    return user

async def get_owner_monitor(monitor_id: int, session: AsyncSession = Depends(get_async_db), user: User = Depends(get_current_user)):
    statement = select(Monitor).where(Monitor.id == monitoir_id, Monitor.owner_id == user.id)
    res = await session.scalar(statement)

    if res is None:
        raise HTTPException(404)

    return res