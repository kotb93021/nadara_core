"""Localized API error catalog — string ``detail`` for old APKs + machine ``code``.

Arabic only when the resolved language is Arabic; every other language → English.
Legacy requests with no language signal keep Arabic (pre-localization behavior).
"""

from __future__ import annotations

from contextvars import ContextVar
from typing import Any, Mapping

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

# ---------------------------------------------------------------------------
# Catalog: stable code → {ar, en}
# Offline review: docs/EXPERT_REVIEW.md → api_errors.catalog
# ---------------------------------------------------------------------------

ERROR_CATALOG: dict[str, dict[str, str]] = {
    # auth
    "invalid_credentials": {
        "ar": "البريد الإلكتروني أو كلمة المرور غير صحيحة",
        "en": "Email or password is incorrect.",
    },
    "invalid_token": {
        "ar": "توكن غير صالح",
        "en": "Invalid token.",
    },
    "token_expired": {
        "ar": "انتهت صلاحية التوكن",
        "en": "Token has expired.",
    },
    "user_not_found": {
        "ar": "المستخدمة غير موجودة",
        "en": "User not found.",
    },
    # verification
    "email_already_registered": {
        "ar": "البريد الإلكتروني مسجّل مسبقًا",
        "en": "Email is already registered.",
    },
    "verification_resend_wait": {
        "ar": "استني دقيقتين قبل ما تطلبي إيميل تحقق تاني.",
        "en": "Please wait two minutes before requesting another verification email.",
    },
    # password
    "reset_link_invalid": {
        "ar": "رابط إعادة التعيين غير صالح أو منتهي الصلاحية.",
        "en": "Reset link is invalid or has expired.",
    },
    # onboarding / profile
    "invalid_birth_date": {
        "ar": "تاريخ الميلاد غير صالح.",
        "en": "Birth date is invalid.",
    },
    "profile_not_found": {
        "ar": "ملف البشرة غير موجود",
        "en": "Skin profile not found.",
    },
    "invalid_skin_type": {
        "ar": "نوع بشرة غير صالح.",
        "en": "Skin type is invalid.",
    },
    "invalid_sensitivity": {
        "ar": "مستوى حساسية غير صالح.",
        "en": "Sensitivity level is invalid.",
    },
    "invalid_sensitivity_mode": {
        "ar": "اختيار الحساسية غير صالح.",
        "en": "Sensitivity choice is invalid.",
    },
    "invalid_sensitivity_trigger": {
        "ar": "مكوّن حساسية غير معروف.",
        "en": "Unknown sensitivity trigger.",
    },
    "sensitivity_triggers_required": {
        "ar": "اختاري مكوّن واحد على الأقل.",
        "en": "Pick at least one trigger.",
    },
    "cycle_data_missing": {
        "ar": "بيانات الدورة غير موجودة",
        "en": "Cycle data not found.",
    },
    # scan / media
    "image_too_large": {
        "ar": "حجم الصورة كبير جداً. برجاء رفع صورة أصغر من 8 ميجابايت.",
        "en": "Image is too large. Please upload an image smaller than 8 MB.",
    },
    "empty_image": {
        "ar": "الصورة المرسلة فارغة.",
        "en": "Uploaded image is empty.",
    },
    "needs_better_photo": {
        "ar": "مقدرناش نقرأ قائمة المكونات. ثبّتي الموبايل، صوّري قائمة INCI بوضوح، وفي إضاءة كويسة.",
        "en": "We could not read an ingredient list. Hold steady, show the INCI list clearly, and use good light.",
    },
    # SCAN-1 — preferred code for unreadable back label (alias copy of needs_better_photo).
    "needs_back_label": {
        "ar": "مقدرناش نقرأ قائمة المكونات من ضهر العبوة. ثبّتي الموبايل، صوّري قائمة INCI بوضوح، وفي إضاءة كويسة.",
        "en": "We could not read the ingredient list on the back of the pack. Hold steady, show the INCI list clearly, and use good light.",
    },
    "scan_timeout": {
        "ar": "التحليل أخد وقت أطول من المتوقع. جرّبي تاني أو صوّري أوضح.",
        "en": "Analysis took too long. Please try again or take a clearer photo.",
    },
    "server_busy": {
        "ar": "السيرفر مشغول دلوقتي. جرّبي بعد شوية.",
        "en": "The server is busy right now. Please try again in a moment.",
    },
    "rate_limited": {
        "ar": "حاولتي كتير في دقيقة واحدة. استني دقيقة وجرّبي تاني.",
        "en": "Too many tries in one minute. Wait a minute and try again.",
    },
    "rate_limited_long": {
        "ar": "حاولتي كتير. جرّبي تاني بعد شوية.",
        "en": "Too many tries. Please try again a bit later.",
    },
    "barcode_already_registered": {
        "ar": "الباركود مسجّل مسبقًا",
        "en": "Barcode is already registered.",
    },
    "product_search_query_required": {
        "ar": "يجب توفير barcode أو query للبحث",
        "en": "Provide a barcode or query to search.",
    },
    "treatment_suggest_failed": {
        "ar": "تعذر اقتراح منتجات لكورس العناية.",
        "en": "Could not suggest products for the care course.",
    },
    "care_course_already_active": {
        "ar": "عندكِ كورس عناية نشط بالفعل.",
        "en": "You already have an active care course.",
    },
    "care_course_face_scan_required": {
        "ar": "اعملي مسح وجه أولًا قبل بدء كورس العناية.",
        "en": "Do a face scan first before starting a care course.",
    },
    "care_course_type_invalid": {
        "ar": "نوع الكورس غير مناسب لنتيجة المسح.",
        "en": "That course type does not match this scan score.",
    },
    "care_course_not_found": {
        "ar": "كورس العناية غير موجود.",
        "en": "Care course not found.",
    },
    "feature_disabled": {
        "ar": "الميزة دي مش متاحة دلوقتي.",
        "en": "This feature is not available right now.",
    },
    "conflicts_need_product": {
        "ar": "أضيفي منتجاً واحداً على الأقل لفحص التعارض.",
        "en": "Add at least one product to check for conflicts.",
    },
    # routine
    "routine_needs_product": {
        "ar": "أضيفي منتجاً واحداً على الأقل.",
        "en": "Add at least one product.",
    },
    "routine_slot_invalid": {
        "ar": "slot يجب أن يكون morning أو evening.",
        "en": "slot must be morning or evening.",
    },
    "routine_date_invalid": {
        "ar": "تاريخ غير صالح. استخدمي YYYY-MM-DD.",
        "en": "Invalid date. Use YYYY-MM-DD.",
    },
    # support
    "support_subject_required": {
        "ar": "اكتبي موضوعًا أوضح شوية.",
        "en": "Please write a clearer subject.",
    },
    "support_details_required": {
        "ar": "اكتبي تفاصيل أكتر عن المشكلة.",
        "en": "Please add more details about the issue.",
    },
    "support_email_invalid": {
        "ar": "إيميل التواصل غير صالح.",
        "en": "Contact email is invalid.",
    },
    "support_send_failed": {
        "ar": "تعذّر إرسال الرسالة دلوقتي. حاولي بعد شوية.",
        "en": "Could not send the message right now. Please try again later.",
    },
    # deprecated / promo / points
    "face_shape_unavailable": {
        "ar": "فيتشر شكل الوجه لم يعد متاحًا.",
        "en": "Face-shape feature is no longer available.",
    },
    "color_analysis_unavailable": {
        "ar": "فيتشر تحليل الألوان الشخصية لم يعد متاحًا.",
        "en": "Personal color-analysis feature is no longer available.",
    },
    "promo_code_invalid": {
        "ar": "كود غير صالح.",
        "en": "Invalid code.",
    },
    "points_event_type_forbidden": {
        "ar": "event_type غير مسموح من العميل.",
        "en": "event_type is not allowed from the client.",
    },
    "points_day_key_invalid": {
        "ar": "day_key غير صالح.",
        "en": "day_key is invalid.",
    },
    # chat
    "message_required": {
        "ar": "اكتبي رسالة.",
        "en": "message_required",
    },
    "message_too_long": {
        "ar": "الرسالة طويلة جدًا.",
        "en": "message_too_long",
    },
    "invalid_source": {
        "ar": "مصدر المحادثة غير صالح.",
        "en": "invalid_source",
    },
    "chat_in_flight": {
        "ar": "لسه بيرد على رسالة سابقة.",
        "en": "chat_in_flight",
    },
    "chat_min_interval": {
        "ar": "استني لحظة قبل ما تبعاتي تاني.",
        "en": "chat_min_interval",
    },
    "context_id_forbidden": {
        "ar": "مقدرش أوصل للسياق ده.",
        "en": "context_id_forbidden",
    },
    "server_error_retry": {
        "ar": "حصل خطأ، حاولي تاني.",
        "en": "Something went wrong. Please try again.",
    },
}

_error_lang_ctx: ContextVar[str] = ContextVar("api_error_lang", default="ar")


def catalog_size() -> int:
    return len(ERROR_CATALOG)


def resolve_error_language(
    *,
    language: str | None = None,
    accept_language: str | None = None,
    user_language: str | None = None,
) -> str:
    """Arabic only for Arabic; anything else → English.

    Legacy: when nothing is provided, keep Arabic (old APK default).
    """
    raw = (language or "").strip()
    if not raw and accept_language:
        # First tag in Accept-Language.
        raw = accept_language.split(",", 1)[0].split(";", 1)[0].strip()
    if not raw and user_language:
        raw = (user_language or "").strip()
    if not raw:
        return "ar"
    if raw.lower().startswith("ar"):
        return "ar"
    return "en"


def current_error_language() -> str:
    return _error_lang_ctx.get()


def set_error_language(lang: str) -> None:
    _error_lang_ctx.set(lang if lang == "ar" else "en")


def localize_error(code: str, language: str | None = None) -> str:
    if language is None:
        lang = current_error_language()
    else:
        lang = "ar" if str(language).strip().lower().startswith("ar") else "en"
    entry = ERROR_CATALOG.get(code)
    if entry is None:
        return code
    return entry["ar"] if lang == "ar" else entry["en"]


class ApiHTTPException(HTTPException):
    """HTTPException whose JSON body is ``{detail: str, code: str}`` (+ optional extras)."""

    def __init__(
        self,
        status_code: int,
        *,
        code: str,
        language: str | None = None,
        headers: Mapping[str, str] | None = None,
        extra: Mapping[str, Any] | None = None,
    ) -> None:
        lang = (
            resolve_error_language(language=language)
            if language is not None
            else current_error_language()
        )
        detail = localize_error(code, lang)
        super().__init__(status_code=status_code, detail=detail, headers=headers)
        self.code = code
        self.extra = dict(extra or {})


def api_error(
    status_code: int,
    code: str,
    *,
    language: str | None = None,
    headers: Mapping[str, str] | None = None,
    extra: Mapping[str, Any] | None = None,
) -> ApiHTTPException:
    return ApiHTTPException(
        status_code,
        code=code,
        language=language,
        headers=headers,
        extra=extra,
    )


async def api_http_exception_handler(request: Request, exc: ApiHTTPException):
    _ = request
    body: dict[str, Any] = {"detail": exc.detail, "code": exc.code}
    if exc.extra:
        body.update(exc.extra)
    return JSONResponse(
        status_code=exc.status_code,
        content=body,
        headers=dict(exc.headers or {}),
    )


class ErrorLanguageMiddleware:
    """Seed error-language ContextVar from query / Accept-Language."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        from starlette.requests import Request as StarletteRequest

        request = StarletteRequest(scope, receive=receive)
        q = request.query_params.get("language")
        accept = request.headers.get("accept-language")
        lang = resolve_error_language(language=q, accept_language=accept)
        token = _error_lang_ctx.set(lang)
        try:
            await self.app(scope, receive, send)
        finally:
            _error_lang_ctx.reset(token)


def register_api_error_handlers(app: Any) -> None:
    app.add_exception_handler(ApiHTTPException, api_http_exception_handler)
    app.add_middleware(ErrorLanguageMiddleware)
