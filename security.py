from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from passlib.context import CryptContext
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlmodel import Session

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    secret_key: str
    algorithm: str = "HS256"
    access_token_expire_days: int = 30


settings = Settings()

SECRET_KEY = settings.secret_key
ALGORITHM = settings.algorithm
ACCESS_TOKEN_EXPIRE_DAYS = settings.access_token_expire_days

security_scheme = HTTPBearer()
# Optional bearer for idempotent delete (still requires a token).
security_scheme_optional = HTTPBearer(auto_error=True)


def hash_password(password: str) -> str:
    """تشفير كلمة المرور قبل تخزينها في قاعدة البيانات."""
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """التحقق من تطابق كلمة المرور المدخلة مع النسخة المشفرة."""
    return pwd_context.verify(plain_password, hashed_password)


def create_access_token(user_id: int) -> str:
    """توليد JWT يحتوي على user_id وينتهي بعد 30 يوماً."""
    expire = datetime.now(timezone.utc) + timedelta(days=ACCESS_TOKEN_EXPIRE_DAYS)
    payload = {"user_id": user_id, "exp": expire}
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def decode_access_token_user_id(token: str) -> int:
    """Decode JWT user_id without checking whether the user row still exists."""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = payload.get("user_id")
        if user_id is None:
            from lib.services.api_errors import api_error

            raise api_error(
                status.HTTP_401_UNAUTHORIZED,
                "invalid_token",
            )
        return int(user_id)
    except jwt.ExpiredSignatureError:
        from lib.services.api_errors import api_error

        raise api_error(
            status.HTTP_401_UNAUTHORIZED,
            "token_expired",
        ) from None
    except jwt.InvalidTokenError:
        from lib.services.api_errors import api_error

        raise api_error(
            status.HTTP_401_UNAUTHORIZED,
            "invalid_token",
        ) from None


def get_token_user_id(
    credentials: HTTPAuthorizationCredentials = Depends(security_scheme),
) -> int:
    """JWT signature/expiry only — used by account deletion (idempotent)."""
    return decode_access_token_user_id(credentials.credentials)


def get_current_user_id(
    credentials: HTTPAuthorizationCredentials = Depends(security_scheme),
) -> int:
    """Valid JWT whose user still exists. Deleted accounts → 401 (tokens invalid)."""
    from database import engine
    from models import User

    user_id = decode_access_token_user_id(credentials.credentials)
    with Session(engine) as session:
        user = session.get(User, user_id)
        if user is None:
            from lib.services.api_errors import api_error

            raise api_error(
                status.HTTP_401_UNAUTHORIZED,
                "invalid_token",
            )
    return user_id
