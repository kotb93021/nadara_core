"""SendGrid transactional email helpers for Ciloria auth flows."""

from __future__ import annotations

import html
import logging
import secrets
from datetime import datetime, timedelta, timezone

import httpx
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)

# Brand tokens (Ciloria design system — as specified for email templates).
_CREAM = "#FDF6F2"
_CORAL = "#E89C8B"
_SAGE = "#4A5D3A"
_BODY = "#5C5248"
_MUTED = "#8A7E76"


class EmailSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    sendgrid_api_key: str = ""
    sendgrid_from_email: str = "hello@ciloria.com"
    sendgrid_from_name: str = "Ciloria"
    support_inbox_email: str = "support@ciloria.com"
    public_api_base_url: str = "https://nadara-core-production.up.railway.app"
    # Public marketing/app site — used for HTTPS email links (Gmail-safe fallback).
    public_web_base_url: str = "https://ciloria.com"
    app_deep_link_scheme: str = "ciloria"


email_settings = EmailSettings()


def generate_secure_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def verification_expiry(hours: int = 24) -> datetime:
    return utcnow() + timedelta(hours=hours)


def reset_expiry(hours: int = 1) -> datetime:
    return utcnow() + timedelta(hours=hours)


def _ensure_aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def is_token_valid(stored: str | None, provided: str, expires_at: datetime | None) -> bool:
    if not stored or not provided or expires_at is None:
        return False
    if not secrets.compare_digest(stored, provided):
        return False
    exp = _ensure_aware(expires_at)
    return exp is not None and exp > utcnow()


def was_issued_within(expires_at: datetime | None, *, ttl: timedelta, window: timedelta) -> bool:
    """True if a token whose absolute expiry is (issued_at + ttl) was issued within `window`."""
    exp = _ensure_aware(expires_at)
    if exp is None:
        return False
    issued_at = exp - ttl
    return utcnow() - issued_at < window


def verify_email_url(token: str) -> str:
    """HTTPS verify link. Prefer ciloria.com when proxied; else API host."""
    web = (email_settings.public_web_base_url or "").rstrip("/")
    if web:
        return f"{web}/verify-email?token={token}"
    base = email_settings.public_api_base_url.rstrip("/")
    return f"{base}/auth/verify-email?token={token}"


def reset_password_deep_link(token: str) -> str:
    """Custom URL scheme only (not Universal / App Links)."""
    scheme = email_settings.app_deep_link_scheme.strip() or "ciloria"
    return f"{scheme}://reset-password?token={token}"


def reset_password_fallback_url(token: str) -> str:
    """HTTPS landing page for email clients (Gmail-safe). Hosted at ciloria.com."""
    web = (email_settings.public_web_base_url or "").rstrip("/")
    if web:
        return f"{web}/reset-password?token={token}"
    base = email_settings.public_api_base_url.rstrip("/")
    return f"{base}/reset-password?token={token}"


def build_delete_account_landing_html() -> str:
    """Public instructions for in-app deletion + email request. No pricing links."""
    support = html.escape(
        (email_settings.support_inbox_email or "support@ciloria.com").strip()
    )
    return f"""<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1"/>
  <title>حذف الحساب | Ciloria</title>
  <style>
    body {{ margin:0; font-family: Georgia, 'Times New Roman', serif;
           background:#FDF6F2; color:#5C5248; }}
    .card {{ max-width:520px; margin:40px auto; padding:28px; background:#fff;
             border-radius:24px; box-shadow:0 8px 24px rgba(232,156,139,0.15); }}
    h1 {{ color:#4A5D3A; font-size:22px; margin:8px 0 16px 0; text-align:center; }}
    h2 {{ color:#4A5D3A; font-size:17px; margin:22px 0 8px 0; }}
    p, li {{ line-height:1.75; margin:0 0 10px 0; }}
    .brand {{ font-size:20px; font-weight:700; color:#4A5D3A; text-align:center; }}
    .en {{ direction:ltr; text-align:left; margin-top:28px; padding-top:20px;
           border-top:1px solid #F0E6E0; }}
    a.mail {{ color:#E89C8B; font-weight:700; word-break:break-all; }}
    .note {{ font-size:13px; color:#8A7E76; background:#FDF6F2; border-radius:14px;
             padding:14px; margin-top:16px; }}
    ul {{ padding-right:18px; margin:0 0 12px 0; }}
    .en ul {{ padding-left:18px; padding-right:0; }}
  </style>
</head>
<body>
  <div class="card">
    <div class="brand">Ciloria</div>
    <h1>حذف حسابكِ</h1>
    <p>تقدري تحذفي حسابكِ وبياناتكِ الشخصية من التطبيق في أي وقت. الحذف نهائي ومش هينفع تتراجعي عنه.</p>
    <h2>من داخل التطبيق</h2>
    <ul>
      <li>افتحي تطبيق <strong>Ciloria</strong> وسجّلي دخولكِ.</li>
      <li>روحي لـ <strong>الملف الشخصي</strong>.</li>
      <li>اضغطي <strong>حذف حسابي</strong>.</li>
      <li>اقرئي التحذير، أكّدي، وأدخلي كلمة السر.</li>
    </ul>
    <p>هنحذف بيانات بشرتكِ، الروتين، الفحوصات، الشات، وسجل الاستخدام المرتبط بحسابكِ.</p>
    <div class="note">
      لو عندكِ اشتراك نشط من متجر التطبيقات، حذف الحساب من Ciloria
      <strong>لا يلغي الاشتراك تلقائيًا</strong>. لازم تلغيه من إعدادات
      الاشتراكات في جهازكِ (App Store أو Google Play) لو حابة توقفيه.
    </div>
    <h2>لو مش قادرة تفتحي التطبيق</h2>
    <p>ابعتي طلب حذف من الإيميل المسجّل عندنا إلى
      <a class="mail" href="mailto:{support}?subject=Delete%20my%20Ciloria%20account">
        {support}
      </a>
      واكتبي فيه: طلب حذف حساب + الإيميل المرتبط بالحساب. هنرد عليكِ ونكمّل الطلب.
    </p>

    <div class="en" lang="en">
      <h1 style="text-align:left;">Delete your account</h1>
      <p>You can permanently delete your Ciloria account and personal data from the app at any time.</p>
      <h2>In the app</h2>
      <ul>
        <li>Open <strong>Ciloria</strong> and sign in.</li>
        <li>Go to <strong>Profile</strong>.</li>
        <li>Tap <strong>Delete my account</strong>.</li>
        <li>Read the warning, confirm, and re-enter your password.</li>
      </ul>
      <p>We delete your skin profile, routines, scans, chat, and usage data tied to your account.</p>
      <div class="note">
        If you have an active app-store subscription, deleting your Ciloria account
        <strong>does not cancel that subscription</strong>. Cancel it in your device’s
        App Store or Google Play subscription settings if you want billing to stop.
      </div>
      <h2>If you can’t open the app</h2>
      <p>Email us from your registered address at
        <a class="mail" href="mailto:{support}?subject=Delete%20my%20Ciloria%20account">{support}</a>
        with subject “Delete my account” and we’ll help complete the request.
      </p>
    </div>
  </div>
</body>
</html>"""


def build_reset_password_landing_html(token: str) -> str:
    """Fallback page: try custom scheme, then clear manual instructions."""
    if not (token or "").strip():
        return """<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1"/>
  <title>إعادة تعيين كلمة السر | Ciloria</title>
  <style>
    body { margin:0; font-family: Georgia, 'Times New Roman', serif;
           background:#FDF6F2; color:#5C5248; }
    .card { max-width:480px; margin:48px auto; padding:28px; background:#fff;
             border-radius:24px; box-shadow:0 8px 24px rgba(232,156,139,0.15);
             text-align:center; }
    h1 { color:#4A5D3A; font-size:22px; margin:12px 0; }
    p { line-height:1.75; margin:0 0 14px 0; }
    .brand { font-size:20px; font-weight:700; color:#4A5D3A; }
  </style>
</head>
<body>
  <div class="card">
    <div class="brand">Ciloria</div>
    <h1>إعادة تعيين كلمة السر</h1>
    <p>الرابط ناقص أو غير صالح. افتحي رابط إعادة التعيين من الإيميل، أو اطلبي رابطًا جديدًا من التطبيق.</p>
  </div>
</body>
</html>"""

    deep = reset_password_deep_link(token)
    safe_token = token.replace('"', "&quot;")
    return f"""<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1"/>
  <title>إعادة تعيين كلمة السر | Ciloria</title>
  <style>
    body {{ margin:0; font-family: Georgia, 'Times New Roman', serif;
           background:#FDF6F2; color:#5C5248; }}
    .card {{ max-width:480px; margin:48px auto; padding:28px; background:#fff;
             border-radius:24px; box-shadow:0 8px 24px rgba(232,156,139,0.15);
             text-align:center; }}
    h1 {{ color:#4A5D3A; font-size:22px; margin:12px 0; }}
    p {{ line-height:1.75; margin:0 0 14px 0; }}
    .brand {{ font-size:20px; font-weight:700; color:#4A5D3A; }}
    .btn {{ display:inline-block; padding:14px 28px; background:#E89C8B; color:#fff;
            text-decoration:none; border-radius:999px; font-weight:700; margin:6px 0; }}
    .btn-secondary {{ background:transparent; color:#4A5D3A; border:1.5px solid #4A5D3A; }}
    .note {{ font-size:13px; color:#8A7E76; background:#FDF6F2; border-radius:14px;
             padding:14px; text-align:right; margin-top:18px; }}
    code {{ word-break:break-all; font-size:12px; color:#E89C8B; }}
  </style>
</head>
<body>
  <div class="card">
    <div class="brand">Ciloria</div>
    <h1>إعادة تعيين كلمة السر</h1>
    <p>هنحاول نفتح تطبيق Ciloria تلقائيًا.</p>
    <p>
      <a class="btn" id="openApp" href="{deep}">فتح التطبيق الآن</a>
    </p>
    <div class="note">
      <strong>لو التطبيق ما اتفتحش تلقائيًا</strong>
      (يحصل أحيانًا من Gmail ومتصفحات الإيميل):
      <ol style="padding-right:18px;margin:8px 0 0 0;text-align:right;">
        <li>افتحي تطبيق <strong>Ciloria</strong> يدويًا من الشاشة الرئيسية.</li>
        <li>ارجعي هنا واضغطي «فتح التطبيق الآن» تاني.</li>
        <li>أو انسخي الرابط الخاص وافتحيه من متصفح Safari/Chrome على الموبايل.</li>
      </ol>
      <p style="margin-top:12px;margin-bottom:0;">رابط التطبيق المباشر:</p>
      <code>{deep}</code>
    </div>
  </div>
  <script>
    (function () {{
      var deep = {deep!r};
      // Attempt custom-scheme open once; do not loop — Gmail in-app browsers often block it.
      try {{ window.location.href = deep; }} catch (e) {{}}
      var btn = document.getElementById('openApp');
      if (btn) {{
        btn.addEventListener('click', function (ev) {{
          // Let the href work; no preventDefault.
        }});
      }}
    }})();
  </script>
  <!-- token retained for future Universal Links: {safe_token[:8]}… -->
</body>
</html>"""


def _button(href: str, label: str) -> str:
    return f"""
      <a href="{href}"
         style="display:inline-block;padding:14px 28px;background-color:{_CORAL};
                color:#ffffff;text-decoration:none;border-radius:999px;
                font-weight:700;font-size:16px;letter-spacing:0.2px;">
        {label}
      </a>
    """


def _email_lang(language: str | None) -> str:
    """ar | en — same normalizer as AI (unsupported → en)."""
    from lib.services.user_language import normalize_user_language

    return normalize_user_language(language)


def _wrap_email(*, title: str, body_html: str, language: str = "ar") -> str:
    lang = _email_lang(language)
    html_lang = "en" if lang == "en" else "ar"
    direction = "ltr" if lang == "en" else "rtl"
    footer = (
        "With love, the Ciloria team 🌿"
        if lang == "en"
        else "مع حب، فريق Ciloria 🌿"
    )
    return f"""<!DOCTYPE html>
<html lang="{html_lang}" dir="{direction}">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1"/>
  <title>{title}</title>
</head>
<body style="margin:0;padding:0;background-color:{_CREAM};font-family:Georgia,'Times New Roman',serif;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0"
         style="background-color:{_CREAM};padding:32px 16px;">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0"
               style="max-width:520px;background:#ffffff;border-radius:24px;
                      overflow:hidden;box-shadow:0 8px 28px rgba(232,156,139,0.18);">
          <tr>
            <td style="padding:28px 28px 8px 28px;text-align:center;">
              <div style="font-size:22px;font-weight:700;color:{_SAGE};letter-spacing:0.4px;">
                Ciloria
              </div>
            </td>
          </tr>
          <tr>
            <td style="padding:8px 28px 32px 28px;color:{_BODY};font-size:16px;line-height:1.7;text-align:center;">
              {body_html}
            </td>
          </tr>
          <tr>
            <td style="padding:0 28px 28px 28px;text-align:center;color:{_MUTED};font-size:12px;">
              {footer}
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


def verification_email_subject(language: str | None = None) -> str:
    if _email_lang(language) == "en":
        return "Welcome to Ciloria — confirm your email 🌸"
    return "أهلاً بيكِ في Ciloria — أكّدي إيميلكِ 🌸"


def reset_password_email_subject(language: str | None = None) -> str:
    if _email_lang(language) == "en":
        return "Reset your password — Ciloria"
    return "إعادة تعيين كلمة السر — Ciloria"


def build_verification_email_html(
    *, first_name: str, token: str, language: str | None = None
) -> str:
    lang = _email_lang(language)
    link = verify_email_url(token)
    if lang == "en":
        name = (first_name or "").strip() or "there"
        body = f"""
      <h1 style="margin:0 0 12px 0;font-size:24px;color:{_SAGE};font-weight:700;">
        Welcome to Ciloria 🌸
      </h1>
      <p style="margin:0 0 18px 0;">Hi {html.escape(name)}, we’re glad you’re here.</p>
      <p style="margin:0 0 24px 0;">
        Confirm your email so we can continue your skincare journey safely.
      </p>
      {_button(link, "Confirm my email")}
      <p style="margin:24px 0 0 0;font-size:13px;color:{_MUTED};">
        This link is valid for 24 hours. If the button doesn’t work, copy this link:<br/>
        <span style="word-break:break-all;color:{_CORAL};">{link}</span>
      </p>
    """
        return _wrap_email(
            title="Confirm email | Ciloria", body_html=body, language=lang
        )

    name = (first_name or "").strip() or "حبيبتي"
    body = f"""
      <h1 style="margin:0 0 12px 0;font-size:24px;color:{_SAGE};font-weight:700;">
        أهلاً بيكِ في Ciloria 🌸
      </h1>
      <p style="margin:0 0 18px 0;">يا {html.escape(name)}، سعيدين بوجودكِ معنا.</p>
      <p style="margin:0 0 24px 0;">
        أكّدي إيميلكِ عشان نكمّل رحلة العناية ببشرتكِ بكل أمان.
      </p>
      {_button(link, "تأكيد إيميلي")}
      <p style="margin:24px 0 0 0;font-size:13px;color:{_MUTED};">
        الرابط صالح لمدة 24 ساعة. لو الزرار مش شغال، انسخي الرابط ده:<br/>
        <span style="word-break:break-all;color:{_CORAL};">{link}</span>
      </p>
    """
    return _wrap_email(
        title="تأكيد الإيميل | Ciloria", body_html=body, language=lang
    )


def build_reset_password_email_html(
    *, first_name: str, token: str, language: str | None = None
) -> str:
    lang = _email_lang(language)
    link = reset_password_fallback_url(token)
    if lang == "en":
        name = (first_name or "").strip() or "there"
        body = f"""
      <h1 style="margin:0 0 12px 0;font-size:24px;color:{_SAGE};font-weight:700;">
        Password reset request
      </h1>
      <p style="margin:0 0 18px 0;">Hi {html.escape(name)}, we received a request to reset your password.</p>
      <p style="margin:0 0 24px 0;">Tap the button below to choose a new password (link valid for one hour).</p>
      {_button(link, "Reset password")}
      <p style="margin:24px 0 0 0;font-size:13px;color:{_MUTED};">
        If you didn’t ask for this, you can ignore this email — your account is unchanged.
      </p>
    """
        return _wrap_email(
            title="Reset password | Ciloria", body_html=body, language=lang
        )

    name = (first_name or "").strip() or "حبيبتي"
    body = f"""
      <h1 style="margin:0 0 12px 0;font-size:24px;color:{_SAGE};font-weight:700;">
        طلبتِ تغيير كلمة السر
      </h1>
      <p style="margin:0 0 18px 0;">يا {html.escape(name)}، استلمنا طلب إعادة تعيين كلمة السر لحسابكِ.</p>
      <p style="margin:0 0 24px 0;">اضغطي الزرار تحت لاختيار كلمة سر جديدة (الرابط صالح لمدة ساعة).</p>
      {_button(link, "إعادة تعيين كلمة السر")}
      <p style="margin:24px 0 0 0;font-size:13px;color:{_MUTED};">
        لو مطلبتيش الطلب ده، تقدري تتجاهلي الإيميل بأمان — حسابكِ زي ما هو.
      </p>
    """
    return _wrap_email(
        title="إعادة تعيين كلمة السر | Ciloria", body_html=body, language=lang
    )

async def send_email(
    *,
    to_email: str,
    subject: str,
    html_content: str,
    reply_to: str | None = None,
) -> bool:
    """Send via SendGrid. Returns False (and logs) when misconfigured or API fails —
    callers should not leak whether an email exists based on this alone."""
    api_key = (email_settings.sendgrid_api_key or "").strip()
    if not api_key:
        logger.warning("SENDGRID_API_KEY missing — skipping email to %s", to_email)
        return False

    payload: dict = {
        "personalizations": [{"to": [{"email": to_email}]}],
        "from": {
            "email": email_settings.sendgrid_from_email,
            "name": email_settings.sendgrid_from_name,
        },
        "subject": subject,
        "content": [{"type": "text/html", "value": html_content}],
    }
    reply = (reply_to or "").strip()
    if reply:
        payload["reply_to"] = {"email": reply}

    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            response = await client.post(
                "https://api.sendgrid.com/v3/mail/send",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
        if response.status_code >= 300:
            logger.error(
                "SendGrid error %s: %s",
                response.status_code,
                response.text[:500],
            )
            return False
        return True
    except Exception:
        logger.exception("SendGrid request failed for %s", to_email)
        return False


def build_support_request_email_html(
    *,
    subject: str,
    body: str,
    user_email: str,
    subscription_tier: str,
    app_version: str,
    user_name: str = "",
) -> str:
    name = html.escape((user_name or "").strip() or "—")
    safe_subject = html.escape((subject or "").strip() or "—")
    safe_body = html.escape((body or "").strip() or "—").replace("\n", "<br/>")
    safe_email = html.escape((user_email or "").strip() or "—")
    tier = html.escape((subscription_tier or "free").strip() or "free")
    version = html.escape((app_version or "").strip() or "—")
    content = f"""
      <h1 style="margin:0 0 12px 0;font-size:22px;color:{_SAGE};font-weight:700;">
        رسالة دعم فني من التطبيق
      </h1>
      <p style="margin:0 0 10px 0;text-align:right;"><strong>الاسم:</strong> {name}</p>
      <p style="margin:0 0 10px 0;text-align:right;"><strong>إيميل المستخدمة:</strong> {safe_email}</p>
      <p style="margin:0 0 10px 0;text-align:right;"><strong>الاشتراك:</strong> {tier}</p>
      <p style="margin:0 0 10px 0;text-align:right;"><strong>نسخة التطبيق:</strong> {version}</p>
      <p style="margin:0 0 10px 0;text-align:right;"><strong>الموضوع:</strong> {safe_subject}</p>
      <div style="margin:18px 0 0 0;padding:16px;background:{_CREAM};border-radius:14px;
                  text-align:right;color:{_BODY};line-height:1.7;">
        <strong>التفاصيل</strong><br/>{safe_body}
      </div>
    """
    return _wrap_email(title="دعم فني | Ciloria", body_html=content)


async def send_support_request_email(
    *,
    subject: str,
    body: str,
    user_email: str,
    subscription_tier: str,
    app_version: str,
    user_name: str = "",
) -> bool:
    inbox = (email_settings.support_inbox_email or "support@ciloria.com").strip()
    html = build_support_request_email_html(
        subject=subject,
        body=body,
        user_email=user_email,
        subscription_tier=subscription_tier,
        app_version=app_version,
        user_name=user_name,
    )
    mail_subject = f"[Ciloria Support] {(subject or '').strip()[:80] or 'رسالة جديدة'}"
    return await send_email(
        to_email=inbox,
        subject=mail_subject,
        html_content=html,
        reply_to=user_email,
    )


async def send_verification_email(
    *,
    to_email: str,
    full_name: str,
    token: str,
    language: str | None = None,
) -> bool:
    first = (full_name or "").strip().split()[:1]
    first_name = first[0] if first else ""
    html = build_verification_email_html(
        first_name=first_name, token=token, language=language
    )
    return await send_email(
        to_email=to_email,
        subject=verification_email_subject(language),
        html_content=html,
    )


async def send_reset_password_email(
    *,
    to_email: str,
    full_name: str,
    token: str,
    language: str | None = None,
) -> bool:
    first = (full_name or "").strip().split()[:1]
    first_name = first[0] if first else ""
    html = build_reset_password_email_html(
        first_name=first_name, token=token, language=language
    )
    return await send_email(
        to_email=to_email,
        subject=reset_password_email_subject(language),
        html_content=html,
    )
