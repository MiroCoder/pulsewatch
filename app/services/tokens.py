import jwt, os
from dotenv import load_dotenv
import time

load_dotenv()

JWT_SECRET = os.environ["JWT_SECRET_KEY"]

def create_access_token(user_id: int) -> str:
    now = time.time()
    expire = int(now + 1800)
    payload = {"sub": str(user_id), "exp": expire}

    return jwt.encode(payload, JWT_SECRET, algorithm="HS256")

def decode_access_token(token: str):
    return jwt.decode(token, JWT_SECRET, algorithms=["HS256"], options={"require": ["sub","exp"]})

