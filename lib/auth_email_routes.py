"""Auth email verification + password-reset routes."""

from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, EmailStr, Field
from sqlmodel import Session, select

from database import get_session
from lib.services.email_service import (
    build_reset_password_landing_html,
    generate_secure_token,
    is_token_valid,
    reset_expiry,
    send_reset_password_email,
    send_verification_email,
    verification_expiry,
    was_issued_within,
)
from models import User
from security import get_current_user_id, hash_password

router = APIRouter(prefix="/auth", tags=["auth"])

_VERIFY_TTL = timedelta(hours=24)
_RESET_TTL = timedelta(hours=1)
_RESEND_WINDOW = timedelta(minutes=2)


class MessageResponse(BaseModel):
    message: str
    ok: bool = True


class ResendVerificationRequest(BaseModel):
    email: EmailStr
    language: str | None = None


class ForgotPasswordRequest(BaseModel):
    email: EmailStr
    language: str | None = None


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=10)
    new_password: str = Field(min_length=6)


class VerificationStatusResponse(BaseModel):
    email: str
    email_verified: bool


def _html_page(*, title: str, heading: str, body: str, ok: bool) -> str:
    accent = "#7E9B63" if ok else "#C48A8A"
    return f"""<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1"/>
  <title>{title}</title>
</head>
<body style="margin:0;font-family:Georgia,serif;background:#FDF6F2;color:#5C5248;">
  <div style="max-width:480px;margin:48px auto;padding:28px;background:#fff;
              border-radius:24px;box-shadow:0 8px 24px rgba(232,156,139,0.15);text-align:center;">
    <div style="font-size:20px;font-weight:700;color:#4A5D3A;margin-bottom:8px;">Ciloria</div>
    <h1 style="color:{accent};font-size:22px;margin:12px 0;">{heading}</h1>
    <p style="line-height:1.7;margin:0;">{body}</p>
  </div>
</body>
</html>"""


def _issue_verification_token(user: User) -> str:
    token = generate_secure_token()
    user.verification_token = token
    user.verification_token_expiry = verification_expiry(24)
    user.email_verified = False
    return token


def _email_language_for_user(
    request_language: str | None, user: User | None
) -> str:
    """Prefer request language, else stored user.language, else ar."""
    from lib.services.user_language import resolve_request_language

    return resolve_request_language(request_language, user)


async def issue_and_send_verification(
    user: User,
    session: Session,
    *,
    language: str | None = None,
) -> None:
    token = _issue_verification_token(user)
    session.add(user)
    session.commit()
    await send_verification_email(
        to_email=user.email,
        full_name=user.full_name or "",
        token=token,
        language=_email_language_for_user(language, user),
    )


@router.get("/verify-email", response_class=HTMLResponse)
def verify_email(
    token: str = Query(min_length=10),
    session: Session = Depends(get_session),
):
    user = session.exec(
        select(User).where(User.verification_token == token)
    ).first()
    if user is None or not is_token_valid(
        user.verification_token, token, user.verification_token_expiry
    ):
        return HTMLResponse(
            content=_html_page(
                title="رابط غير صالح | Ciloria",
                heading="الرابط غير صالح أو منتهي",
                body="جرّبي طلب إيميل تحقق جديد من التطبيق.",
                ok=False,
            ),
            status_code=400,
        )

    already_verified = bool(user.email_verified)
    user.email_verified = True
    user.verification_token = None
    user.verification_token_expiry = None
    session.add(user)
    session.commit()

    if not already_verified and user.user_id is not None:
        try:
            from lib.services.points_service import (
                on_email_verified,
                run_in_award_session,
            )

            # Separate session: Postgres IntegrityError must not undo verify.
            run_in_award_session(on_email_verified, user_id=int(user.user_id))
        except Exception:
            import logging

            logging.getLogger(__name__).exception(
                "points on email_verified failed (non-fatal)"
            )

    return HTMLResponse(
        content=_html_page(
            title="تم التأكيد | Ciloria",
            heading="تم تأكيد إيميلكِ ✨",
            body="رجّعي لتطبيق Ciloria وكمّلي رحلتكِ بكل أمان.",
            ok=True,
        )
    )


@router.post("/resend-verification", response_model=MessageResponse)
async def resend_verification(
    payload: ResendVerificationRequest,
    session: Session = Depends(get_session),
):
    # Always return the same message to avoid email enumeration.
    generic = MessageResponse(
        message="لو الإيميل مسجّل وهحتاج تحقق، هيوصلك رابط خلال دقايق.",
    )
    user = session.exec(select(User).where(User.email == payload.email)).first()
    if user is None:
        return generic
    if user.email_verified:
        return MessageResponse(message="الإيميل مؤكد بالفعل.")

    if was_issued_within(
        user.verification_token_expiry,
        ttl=_VERIFY_TTL,
        window=_RESEND_WINDOW,
    ):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="استني دقيقتين قبل ما تطلبي إيميل تحقق تاني.",
        )

    # Persist request language when provided (unsupported → ar).
    if payload.language is not None and str(payload.language).strip():
        from lib.services.user_language import apply_user_language

        apply_user_language(user, payload.language)
        session.add(user)
        session.commit()

    await issue_and_send_verification(
        user, session, language=payload.language
    )
    return generic


@router.post("/forgot-password", response_model=MessageResponse)
async def forgot_password(
    payload: ForgotPasswordRequest,
    session: Session = Depends(get_session),
):
    # Always return the same message to avoid email enumeration.
    generic = MessageResponse(
        message="لو الإيميل ده مسجل عندنا، هيوصلك رابط الاستعادة خلال دقايق.",
    )
    user = session.exec(select(User).where(User.email == payload.email)).first()
    if user is None:
        return generic

    if was_issued_within(
        user.reset_password_token_expiry,
        ttl=_RESET_TTL,
        window=_RESEND_WINDOW,
    ):
        # Soft rate-limit without revealing account existence.
        return generic

    if payload.language is not None and str(payload.language).strip():
        from lib.services.user_language import apply_user_language

        apply_user_language(user, payload.language)

    token = generate_secure_token()
    user.reset_password_token = token
    user.reset_password_token_expiry = reset_expiry(1)
    session.add(user)
    session.commit()

    await send_reset_password_email(
        to_email=user.email,
        full_name=user.full_name or "",
        token=token,
        language=_email_language_for_user(payload.language, user),
    )
    return generic


@router.post("/reset-password", response_model=MessageResponse)
def reset_password(
    payload: ResetPasswordRequest,
    session: Session = Depends(get_session),
):
    user = session.exec(
        select(User).where(User.reset_password_token == payload.token)
    ).first()
    if user is None or not is_token_valid(
        user.reset_password_token,
        payload.token,
        user.reset_password_token_expiry,
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="رابط إعادة التعيين غير صالح أو منتهي الصلاحية.",
        )

    user.hashed_password = hash_password(payload.new_password)
    user.reset_password_token = None
    user.reset_password_token_expiry = None
    session.add(user)
    session.commit()
    return MessageResponse(message="تم تحديث كلمة السر بنجاح. تقدري تسجّلي دخولكِ دلوقتي.")


@router.get("/reset-password-link", response_class=HTMLResponse)
def reset_password_link(token: str = Query(min_length=10)):
    """Legacy HTTPS fallback (prefer https://ciloria.com/reset-password)."""
    return HTMLResponse(content=build_reset_password_landing_html(token))


@router.get("/verification-status", response_model=VerificationStatusResponse)
def verification_status(
    user_id: int = Depends(get_current_user_id),
    session: Session = Depends(get_session),
):
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="المستخدمة غير موجودة")
    return VerificationStatusResponse(
        email=user.email,
        email_verified=bool(user.email_verified),
    )
