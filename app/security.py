import re
from datetime import datetime, timezone, timedelta
from jose import jwt, JWTError, ExpiredSignatureError
from passlib.context import CryptContext
from app.config import settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

PASSWORD_VERIFY = re.compile(r"^(?=.*[A-Za-z])(?=.*\d)(?=.*[^A-Za-z0-9]).{8,}$")

def validate_password(password: str):
    if not PASSWORD_VERIFY.match(password or ""):
        raise ValueError(
            "Password must be at least 8 characters and include letters, numbers, and at least one special character."
        )

def hash_password(password: str):
    return pwd_context.hash(password[:72])

def verify_password(password: str, cur_password: str):
    return pwd_context.verify(password[:72], cur_password)

def now_utc():
    return datetime.now(timezone.utc)


def build_token_payload(user_id: int, token_type: str, exp: datetime, org_context: dict | None = None):
    payload = {
        "sub": str(user_id),
        "type": token_type,
        "exp": exp,
        "org_id": None,
        "db_name": None,
        "role": None,
    }
    if org_context:
        payload.update(
            {
                "org_id": org_context.get("org_id"),
                "db_name": org_context.get("db_name"),
                "role": org_context.get("role"),
            }
        )
    return payload


def create_access_token(user_id: int, org_context: dict | None = None):
    exp = now_utc() + timedelta(minutes=settings.ACCESS_TOKEN_MINUTES)
    payload = build_token_payload(user_id, "access", exp, org_context)
    token = jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return token, exp.replace(tzinfo=None)


def create_refresh_token(user_id: int):
    exp = now_utc() + timedelta(days=settings.REFRESH_TOKEN_DAYS)
    payload = build_token_payload(user_id, "refresh", exp)
    token = jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return token, exp.replace(tzinfo=None)


def decode_token(token: str):
    try:
        return jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    except ExpiredSignatureError:
        raise ValueError("Token expired")
    except JWTError:
        raise ValueError("Invalid token")


def decode_token_allow_expired(token: str):
    try:
        return jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM], options={"verify_exp": False})
    except JWTError:
        raise ValueError("Invalid token")