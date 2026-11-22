import asyncio
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
import json
import logging
import os
import time
from typing import Any, Optional

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import HTMLResponse, JSONResponse, Response
from pydantic import BaseModel, EmailStr, Field
from slowapi.errors import RateLimitExceeded
from sqlmodel import Session, or_, select

from lib.limiter import limiter, user_or_ip_key

import ai_service
from ai_service import (
    NAME_PLACEHOLDER,
    HarmfulIngredient,
    RecommendedAlternative,
    SKIN_TYPE_IDS,
    SENSITIVITY_LEVEL_IDS,
    _normalize_country_code,
    _normalize_cycle_phase,
    _normalize_language,
    analyze_face_skin,
    analyze_ingredients,
    analyze_skin_type,
    extract_package_from_image,
    first_name,
    generate_daily_tip,
    generate_routine_from_owned_products,
    generate_skin_routine,
    recommend_treatment_course,
)
from lib.services.ingredient_lookup_service import (
    resolve_ingredients_by_product_identity,
    usable_inci_from_photo,
)
from lib.services.gemini_errors import (
    classify_gemini_error,
    sync_call_with_gemini_retries,
)
from lib.services.scan_events import record_scan_event
from lib.services.scan_ingredient_policy import (
    OBF_ATTRIBUTION,
    decide_ingredient_tier,
    host_from_url,
    list_ingredients,
)
from lib.services.ingredient_guidance import build_scan_guidance
from lib.services.owned_products_eligibility import (
    CHAT_PREFILL_KEY,
    build_missing_entries,
    partition_owned_products,
)
from lib.services.routine_candidates import build_routine_candidates
from lib.services.routine_from_products_v2 import (
    goal_labels_for,
    goal_notes_for,
    text_matches_language,
    partition_owned_products_by_ids,
    personalized_from_sources,
)
from lib.services.routine_goals import (
    build_routine_goals,
    face_scan_is_fresh,
    latest_face_scan,
    normalize_selected_goals,
)
from lib.services.routine_taxonomy import (
    coerce_product_category,
    to_legacy_category,
)
from database import create_db_and_tables, get_session
from lib.services.conflict_checker_service import (
    conflict_checker_service,
    to_basic_conflicts,
)
from lib.services.paymob_service import (
    PaymobServiceError,
    normalize_plan_type,
    paymob_service,
)
from lib.services.tier_gate import (
    FEATURE_LIMIT_CODE,
    FEATURE_LOCKED_CODE,
    daily_limit_for,
    effective_tier,
    enforce_feature_access,
    get_daily_usage_count,
    increment_usage,
    release_daily_usage,
    require_feature,
    require_tier,
    try_reserve_daily_usage,
    utc_day_resets_at,
)
from models import (
    ChatMessage,
    FaceScan,
    MenstrualCycle,
    MissingProduct,
    PaymentOrder,
    Product,
    PromoRedemption,
    RoutineDailyCompletion,
    ScanHistory,
    SkinProfile,
    User,
    UserLatestRoutine,
)
from lib.services.care_course_service import (
    course_to_dict,
    get_active_course,
    set_course_status,
    start_care_course,
)
from lib.services.chat_context import (
    build_contextual_greeting,
    normalize_context_language,
    parse_context_payload,
    resolve_greeting_object_name,
    whitelist_client_context,
)
from lib.services.chat_service import (
    CHAT_FEATURE,
    CHAT_MAX_INPUT_CHARS,
    ChatInFlightError,
    ChatRateLimitError,
    acquire_chat_inflight,
    detect_distress,
    generate_settled_reply,
    load_chat_history,
    persist_exchange,
    purge_expired_chat_messages,
    release_chat_inflight,
    resolve_context_id,
    validate_source,
)
from scan_cache import build_ingredients_hash, normalize_ingredients
from security import (
    create_access_token,
    get_current_user_id,
    get_token_user_id,
    hash_password,
    verify_password,
)
from lib.auth_email_routes import issue_and_send_verification, router as auth_email_router
from lib.services.email_service import (
    build_delete_account_landing_html,
    build_reset_password_landing_html,
)
from lib.services.latest_routine import (
    KIND_GENERAL,
    KIND_OWNED_PRODUCTS,
    upsert_latest_routine,
)
from lib.services.api_errors import (
    api_error,
    register_api_error_handlers,
)
from lib.services.user_language import (
    apply_user_language,
    normalize_user_language,
    resolve_request_language,
)
from lib.services.points_routes import router as points_router
from lib.services.points_service import (
    on_profile_complete,
    on_routine_slot_completed,
    on_scan_success,
    run_in_award_session,
)
from lib.services.user_data_purge import purge_user_data

logger = logging.getLogger(__name__)

# Prevents memory exhaustion from oversized uploads (product photos / selfies).
MAX_IMAGE_UPLOAD_BYTES = 8 * 1024 * 1024  # 8 MB

def _http_502(exc: BaseException, *, context: str) -> HTTPException:
    """Log the full exception server-side; return a safe generic detail."""
    # Prefer active exception traceback when called from an `except` block.
    logger.exception("%s (%s)", context, type(exc).__name__)
    return api_error(status.HTTP_502_BAD_GATEWAY, "server_error_retry")


def _enforce_max_image_size(image_bytes: bytes) -> None:
    if len(image_bytes) > MAX_IMAGE_UPLOAD_BYTES:
        raise api_error(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            "image_too_large",
        )


async def _chat_retention_loop() -> None:
    """Purge chat rows older than 30 days. Day boundary for quotas is UTC
    (FeatureUsage); retention uses created_at wall clock (~UTC on Railway)."""
    while True:
        try:
            from database import engine

            with Session(engine) as session:
                deleted = purge_expired_chat_messages(session)
                if deleted:
                    logger.info("chat retention purged %s messages", deleted)
        except Exception:
            logger.exception("chat retention job failed")
        await asyncio.sleep(6 * 3600)


@asynccontextmanager
async def lifespan(app: FastAPI):
    create_db_and_tables()
    # Fail loud if the ban list was not packaged into the image (empty list
    # would silently disable brand recommendations blocking).
    from lib.services.chat_brand_ban import ensure_banned_brands_ready

    ensure_banned_brands_ready()
    retention_task = asyncio.create_task(_chat_retention_loop())
    try:
        yield
    finally:
        retention_task.cancel()
        try:
            await retention_task
        except asyncio.CancelledError:
            pass


app = FastAPI(title="Nadara Core | Ciloria skincare assistant API", lifespan=lifespan)
app.state.limiter = limiter


def _rate_limit_code(exc: RateLimitExceeded) -> str:
    """``rate_limited`` ("wait a minute") only when the window is ≤ 1 minute."""
    try:
        window_s = int(exc.limit.limit.get_expiry())
    except Exception:
        return "rate_limited_long"
    return "rate_limited" if window_s <= 60 else "rate_limited_long"


async def _rate_limit_envelope_handler(request: Request, exc: RateLimitExceeded):
    """Return {detail, code, guidance} — never SlowAPI's plain string body."""
    from lib.services.api_errors import (
        current_error_language,
        localize_error,
        resolve_error_language,
    )

    lang = resolve_error_language(
        language=request.query_params.get("language"),
        accept_language=request.headers.get("accept-language"),
    ) or current_error_language()
    # Form language for multipart /scan/analyze is not available on the exception
    # path; Accept-Language / query cover mobile + eval clients.
    code = _rate_limit_code(exc)
    detail = localize_error(code, lang)
    guidance = _guidance_for_scan(
        skin_type=None,
        concerns=None,
        harmful_ingredients=None,
        sensitivity_level=None,
        language=lang,
        category="general",
    )
    # SCAN-1 FINISH D: rate-limit on analyze is a quota_denied exit.
    try:
        path = (request.url.path or "").rstrip("/")
        if path.endswith("/scan/analyze"):
            from database import engine as _eng
            from sqlmodel import Session as _S

            with _S(_eng) as _sess:
                record_scan_event(
                    _sess,
                    user_id=None,
                    country="",
                    outcome="quota_denied",
                    layer="none",
                    ingredient_basis="none",
                    calls=[],
                    latency_ms=0,
                )
    except Exception:
        logger.exception("scan_event rate-limit emit failed (non-fatal)")
    return JSONResponse(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        content={
            "detail": detail,
            "code": code,
            "guidance": guidance.model_dump(),
        },
    )


app.add_exception_handler(RateLimitExceeded, _rate_limit_envelope_handler)
register_api_error_handlers(app)
app.include_router(auth_email_router)
app.include_router(points_router)


@app.get("/")
def root():
    return {"service": "nadara_core", "status": "ok"}


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/reset-password", response_class=HTMLResponse, include_in_schema=False)
def web_reset_password_landing(token: str | None = Query(default=None, min_length=10)):
    """Public HTTPS fallback for email clients — map https://ciloria.com/reset-password here."""
    return HTMLResponse(content=build_reset_password_landing_html(token or ""))


@app.get("/delete-account", response_class=HTMLResponse, include_in_schema=False)
def web_delete_account_landing():
    """Public Apple/Google account-deletion instructions — no subscribe/pricing links."""
    return HTMLResponse(content=build_delete_account_landing_html())


@app.get("/verify-email", response_class=HTMLResponse, include_in_schema=False)
def web_verify_email_landing(
    token: str = Query(min_length=10),
    session: Session = Depends(get_session),
):
    """Public HTTPS verify page — map https://ciloria.com/verify-email here."""
    from lib.auth_email_routes import verify_email as _verify_email

    return _verify_email(token=token, session=session)


# 1. طلب التسجيل (إضافة حقل الباسورد الحقيقي)
class RegisterRequest(BaseModel):
    full_name: str
    email: EmailStr
    password: str
    birth_date: date | None = None
    city: str = ""
    country: str = "EG"
    language: str | None = None
    skin_type: str | None = None
    sensitivity_level: str | None = None


# 2. رد التسجيل (أمنيًا: ممنوع نرجع الباسورد أو الـ Hash في الـ Response!)
class RegisterResponse(BaseModel):
    user_id: int
    full_name: str
    email: str
    birth_date: date
    city: str
    country: str = "EG"
    language: str = "ar"
    skin_type: str | None = None
    sensitivity_level: str | None = None
    email_verified: bool = False


async def _register_user(
    payload: RegisterRequest,
    session: Session,
) -> RegisterResponse:
    existing_user = session.exec(select(User).where(User.email == payload.email)).first()
    if existing_user:
        raise api_error(
            status.HTTP_400_BAD_REQUEST,
            "email_already_registered",
            language=payload.language,
        )

    encrypted_pass = hash_password(payload.password)
    resolved_birth_date = payload.birth_date or date(2000, 1, 1)
    resolved_city = payload.city.strip() or "—"
    resolved_country = (payload.country or "").strip().upper()
    country_source: str | None = None
    if len(resolved_country) == 2 and resolved_country.isalpha():
        country_source = "device_region"
    else:
        # Keep DB default EG but mark source unknown until a real sync.
        resolved_country = "EG"
        country_source = None

    resolved_language = normalize_user_language(payload.language or "ar")
    user = User(
        full_name=payload.full_name,
        email=payload.email,
        hashed_password=encrypted_pass,
        city=resolved_city,
        country=resolved_country,
        country_source=country_source,
        country_updated_at=(
            datetime.now(timezone.utc).replace(tzinfo=None)
            if country_source
            else None
        ),
        language=resolved_language,
        birth_date=resolved_birth_date,
        email_verified=False,
    )
    session.add(user)
    session.flush()

    skin_profile: SkinProfile | None = None
    if payload.skin_type and payload.sensitivity_level:
        skin_profile = SkinProfile(
            user_id=user.user_id,
            skin_type=payload.skin_type,
            sensitivity_level=payload.sensitivity_level,
        )
        session.add(skin_profile)

    session.commit()
    session.refresh(user)
    if skin_profile is not None:
        session.refresh(skin_profile)

    try:
        await issue_and_send_verification(
            user, session, language=resolved_language
        )
        session.refresh(user)
    except Exception:
        logger.exception("Failed to send verification email to %s", user.email)

    return RegisterResponse(
        user_id=user.user_id,
        full_name=user.full_name,
        email=user.email,
        birth_date=user.birth_date,
        city=user.city,
        country=getattr(user, "country", None) or resolved_country,
        language=getattr(user, "language", None) or resolved_language,
        skin_type=skin_profile.skin_type if skin_profile else None,
        sensitivity_level=skin_profile.sensitivity_level if skin_profile else None,
        email_verified=bool(user.email_verified),
    )


@app.post("/register", response_model=RegisterResponse, status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest, session: Session = Depends(get_session)):
    return await _register_user(payload, session)


@app.post("/auth/register", response_model=RegisterResponse, status_code=status.HTTP_201_CREATED)
async def auth_register(payload: RegisterRequest, session: Session = Depends(get_session)):
    return await _register_user(payload, session)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    full_name: str = ""
    user_id: int | None = None
    email_verified: bool = False


@app.post("/login", response_model=LoginResponse)
@limiter.limit("10/minute")
def login(
    request: Request,
    payload: LoginRequest,
    session: Session = Depends(get_session),
):
    user = session.exec(select(User).where(User.email == payload.email)).first()
    if not user or not verify_password(payload.password, user.hashed_password):
        raise api_error(
            status.HTTP_401_UNAUTHORIZED,
            "invalid_credentials",
        )

    access_token = create_access_token(user.user_id)
    return LoginResponse(
        access_token=access_token,
        full_name=user.full_name or "",
        user_id=user.user_id,
        email_verified=bool(getattr(user, "email_verified", False)),
    )


_COUNTRY_SOURCES = frozenset({"device_region", "weather_location", "user_set"})


class CountryUpdateRequest(BaseModel):
    country: str
    # device_region | weather_location | user_set
    source: str = "device_region"


class CountryUpdateResponse(BaseModel):
    country: str
    country_source: str | None = None
    updated: bool = True


def _valid_iso_country(code: str) -> bool:
    return len(code) == 2 and code.isalpha() and code.isupper()


class LanguageUpdateRequest(BaseModel):
    language: str


class LanguageUpdateResponse(BaseModel):
    language: str


@app.put("/api/v1/me/language", response_model=LanguageUpdateResponse)
@app.patch("/api/v1/me/language", response_model=LanguageUpdateResponse)
def update_my_language(
    payload: LanguageUpdateRequest,
    user_id: int = Depends(get_current_user_id),
    session: Session = Depends(get_session),
):
    """Persist app language preference (ar|en; unsupported → en)."""
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="User not found.")
    normalized = apply_user_language(user, payload.language)
    session.add(user)
    session.commit()
    session.refresh(user)
    return LanguageUpdateResponse(language=normalized)


@app.put("/api/v1/me/country", response_model=CountryUpdateResponse)
@app.patch("/api/v1/me/country", response_model=CountryUpdateResponse)
def update_my_country(
    payload: CountryUpdateRequest,
    user_id: int = Depends(get_current_user_id),
    session: Session = Depends(get_session),
):
    """Sync auto-detected country (no user prompt). Never overwrites user_set."""
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="User not found.")

    code = (payload.country or "").strip().upper()
    source = (payload.source or "device_region").strip().lower()
    if source not in _COUNTRY_SOURCES:
        source = "device_region"

    # Invalid codes are ignored (no 400) so a bad device locale never breaks sync.
    if not _valid_iso_country(code):
        return CountryUpdateResponse(
            country=getattr(user, "country", None) or "EG",
            country_source=getattr(user, "country_source", None),
            updated=False,
        )

    existing_source = (getattr(user, "country_source", None) or "").strip().lower()
    if existing_source == "user_set" and source != "user_set":
        return CountryUpdateResponse(
            country=user.country,
            country_source=user.country_source,
            updated=False,
        )

    user.country = code
    user.country_source = source
    user.country_updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    session.add(user)
    session.commit()
    session.refresh(user)
    return CountryUpdateResponse(
        country=user.country,
        country_source=user.country_source,
        updated=True,
    )


def _age_range_from_birth_date(birth: date) -> str:
    today = date.today()
    age = today.year - birth.year - (
        (today.month, today.day) < (birth.month, birth.day)
    )
    if age < 18:
        return "under_18"
    if age <= 24:
        return "18_24"
    if age <= 34:
        return "25_34"
    if age <= 44:
        return "35_44"
    return "45_plus"


class ProfileCreate(BaseModel):
    skin_type: str
    sensitivity_level: str
    # PROMPT 55A — additive; old apps omit these and keep using sensitivity_level.
    sensitivity_mode: str | None = None
    sensitivity_triggers: list[str] | None = None
    age_range: str = ""
    birth_date: date | None = None
    language: str | None = None
    # Same bounds as mobile onboarding (cycle 20–45, period 2–10).
    cycle_length: int = Field(
        default=28,
        ge=20,
        le=45,
        description="Cycle length in days (20–45), matching onboarding.",
    )
    period_length: int = Field(
        default=5,
        ge=2,
        le=10,
        description="Period length in days (2–10), matching onboarding.",
    )
    cycle_start_date: date


class ProfileResponse(BaseModel):
    skin_type: str
    sensitivity_level: str
    # PROMPT 55A — additive fields (old apps ignore unknowns).
    sensitivity_mode: str = "none"
    sensitivity_triggers: list[str] = Field(default_factory=list)
    age_range: str = ""
    face_shape: str = ""
    undertone: str = ""
    season_basic: str = ""
    season_detailed: str = ""
    birth_date: date | None = None
    cycle_length: int
    period_length: int
    cycle_start_date: date
    current_phase: str
    # PROMPT 46D — care-course kill switch (CARE_COURSE_ENABLED).
    care_course_enabled: bool = True


class ProfileSaveResponse(BaseModel):
    message: str
    profile: ProfileResponse


def _get_latest_cycle(session: Session, user_id: int) -> MenstrualCycle | None:
    return session.exec(
        select(MenstrualCycle)
        .where(MenstrualCycle.user_id == user_id)
        .order_by(MenstrualCycle.cycle_start_date.desc())
    ).first()


def _build_profile_response(
    skin_profile: SkinProfile,
    cycle: MenstrualCycle,
    birth_date: date | None = None,
) -> ProfileResponse:
    from lib.services.care_course_flags import care_course_enabled
    from lib.services.sensitivity_profile import read_profile_sensitivity

    mode, triggers, level = read_profile_sensitivity(skin_profile)

    return ProfileResponse(
        skin_type=skin_profile.skin_type,
        sensitivity_level=level or skin_profile.sensitivity_level,
        sensitivity_mode=mode,
        sensitivity_triggers=list(triggers),
        age_range=skin_profile.age_range or "",
        face_shape=(getattr(skin_profile, "face_shape", None) or "").strip(),
        undertone=(getattr(skin_profile, "undertone", None) or "").strip(),
        season_basic=(getattr(skin_profile, "season_basic", None) or "").strip(),
        season_detailed=(
            getattr(skin_profile, "season_detailed", None) or ""
        ).strip(),
        birth_date=birth_date,
        cycle_length=cycle.cycle_length,
        period_length=cycle.period_length,
        cycle_start_date=cycle.cycle_start_date,
        current_phase=cycle.current_phase,
        care_course_enabled=care_course_enabled(),
    )


def _apply_sensitivity_payload(skin_profile: SkinProfile, payload) -> None:
    """Resolve mode/triggers/level from a profile payload and write onto the row."""
    from lib.services.sensitivity_profile import (
        SensitivityResolveError,
        resolve_sensitivity_fields,
    )

    try:
        mode, triggers, level = resolve_sensitivity_fields(
            sensitivity_mode=getattr(payload, "sensitivity_mode", None),
            sensitivity_triggers=getattr(payload, "sensitivity_triggers", None),
            sensitivity_level=getattr(payload, "sensitivity_level", None),
        )
    except SensitivityResolveError as exc:
        raise api_error(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            exc.code,
            language=getattr(payload, "language", None),
        ) from exc
    skin_profile.sensitivity_mode = mode
    skin_profile.sensitivity_triggers = list(triggers)
    skin_profile.sensitivity_level = level


@app.post("/profile", response_model=ProfileSaveResponse)
def save_profile(
    payload: ProfileCreate,
    user_id: int = Depends(get_current_user_id),
    session: Session = Depends(get_session),
):
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="User not found.")

    resolved_age_range = payload.age_range.strip()
    if payload.birth_date is not None:
        if payload.birth_date > date.today():
            raise api_error(
                status.HTTP_400_BAD_REQUEST,
                "invalid_birth_date",
                language=getattr(payload, "language", None),
            )
        user.birth_date = payload.birth_date
        resolved_age_range = _age_range_from_birth_date(payload.birth_date)
    if payload.language is not None and str(payload.language).strip():
        apply_user_language(user, payload.language)
    session.add(user)

    skin_profile = session.exec(
        select(SkinProfile).where(SkinProfile.user_id == user_id)
    ).first()

    is_first_profile = skin_profile is None
    if skin_profile:
        skin_profile.skin_type = payload.skin_type
        skin_profile.age_range = resolved_age_range
        _apply_sensitivity_payload(skin_profile, payload)
    else:
        skin_profile = SkinProfile(
            user_id=user_id,
            skin_type=payload.skin_type,
            sensitivity_level=payload.sensitivity_level,
            age_range=resolved_age_range,
        )
        _apply_sensitivity_payload(skin_profile, payload)
        session.add(skin_profile)

    latest_cycle = _get_latest_cycle(session, user_id)
    if latest_cycle:
        latest_cycle.cycle_start_date = payload.cycle_start_date
        latest_cycle.cycle_length = payload.cycle_length
        latest_cycle.period_length = payload.period_length
        cycle = latest_cycle
    else:
        cycle = MenstrualCycle(
            user_id=user_id,
            cycle_start_date=payload.cycle_start_date,
            cycle_length=payload.cycle_length,
            period_length=payload.period_length,
        )
        session.add(cycle)

    session.commit()
    session.refresh(skin_profile)
    session.refresh(cycle)
    session.refresh(user)

    if is_first_profile:
        try:
            # Own session: Postgres IntegrityError must not touch profile txn.
            run_in_award_session(on_profile_complete, user_id=user_id)
        except Exception:
            logger.exception("points on profile_complete failed (non-fatal)")

    return ProfileSaveResponse(
        message="تم حفظ ملف البشرة بنجاح",
        profile=_build_profile_response(
            skin_profile,
            cycle,
            birth_date=user.birth_date,
        ),
    )


@app.get("/profile", response_model=ProfileResponse)
def get_profile(
    user_id: int = Depends(get_current_user_id),
    session: Session = Depends(get_session),
):
    skin_profile = session.exec(
        select(SkinProfile).where(SkinProfile.user_id == user_id)
    ).first()
    if skin_profile is None:
        raise api_error(status.HTTP_404_NOT_FOUND, "profile_not_found")

    user = session.get(User, user_id)
    birth = getattr(user, "birth_date", None) if user is not None else None

    latest_cycle = _get_latest_cycle(session, user_id)
    if latest_cycle is None:
        from lib.services.care_course_flags import care_course_enabled

        return ProfileResponse(
            skin_type=skin_profile.skin_type,
            sensitivity_level=skin_profile.sensitivity_level,
            age_range=skin_profile.age_range or "",
            face_shape=(getattr(skin_profile, "face_shape", None) or "").strip(),
            undertone=(getattr(skin_profile, "undertone", None) or "").strip(),
            season_basic=(
                getattr(skin_profile, "season_basic", None) or ""
            ).strip(),
            season_detailed=(
                getattr(skin_profile, "season_detailed", None) or ""
            ).strip(),
            birth_date=birth,
            cycle_length=28,
            period_length=5,
            cycle_start_date=date.today(),
            current_phase="normal",
            care_course_enabled=care_course_enabled(),
        )

    return _build_profile_response(
        skin_profile,
        latest_cycle,
        birth_date=birth,
    )


class PeriodLogRequest(BaseModel):
    cycle_start_date: date
    # Same bounds as mobile onboarding / ProfileCreate.
    cycle_length: int = Field(default=28, ge=20, le=45)
    period_length: int = Field(default=5, ge=2, le=10)


class PeriodLogResponse(BaseModel):
    cycle_id: int
    user_id: int
    cycle_start_date: date
    cycle_length: int
    current_phase: str


@app.post("/period/log", response_model=PeriodLogResponse, status_code=status.HTTP_201_CREATED)
def log_period(
    payload: PeriodLogRequest,
    user_id: int = Depends(get_current_user_id),
    session: Session = Depends(get_session),
):
    user = session.get(User, user_id)
    if not user:
        raise api_error(status.HTTP_404_NOT_FOUND, "user_not_found")

    cycle = MenstrualCycle(
        user_id=user_id,
        cycle_start_date=payload.cycle_start_date,
        cycle_length=payload.cycle_length,
        period_length=payload.period_length,
    )
    session.add(cycle)
    session.commit()
    session.refresh(cycle)

    return PeriodLogResponse(
        cycle_id=cycle.cycle_id,
        user_id=cycle.user_id,
        cycle_start_date=cycle.cycle_start_date,
        cycle_length=cycle.cycle_length,
        current_phase=cycle.current_phase,
    )


class ProductCreateRequest(BaseModel):
    product_name: str
    brand: str
    category: str
    barcode: Optional[str] = None


class ProductResponse(BaseModel):
    product_id: int
    product_name: str
    brand: str
    category: str
    barcode: Optional[str] = None


@app.post("/products", response_model=ProductResponse, status_code=status.HTTP_201_CREATED)
def create_product(
    payload: ProductCreateRequest,
    user_id: int = Depends(get_current_user_id),
    session: Session = Depends(get_session),
):
    if payload.barcode:
        existing_product = session.exec(
            select(Product).where(Product.barcode == payload.barcode)
        ).first()
        if existing_product:
            raise api_error(status.HTTP_400_BAD_REQUEST, "barcode_already_registered")

    product = Product(
        product_name=payload.product_name,
        brand=payload.brand,
        category=payload.category,
        barcode=payload.barcode,
    )
    session.add(product)
    session.commit()
    session.refresh(product)

    return ProductResponse(
        product_id=product.product_id,
        product_name=product.product_name,
        brand=product.brand,
        category=product.category,
        barcode=product.barcode,
    )


@app.get("/products/search", response_model=list[ProductResponse])
def search_products(
    barcode: Optional[str] = Query(default=None),
    query: Optional[str] = Query(default=None),
    session: Session = Depends(get_session),
):
    if not barcode and not query:
        raise api_error(status.HTTP_400_BAD_REQUEST, "product_search_query_required")

    statement = select(Product)

    if barcode:
        statement = statement.where(Product.barcode == barcode)

    if query:
        statement = statement.where(
            or_(
                Product.product_name.contains(query),
                Product.brand.contains(query),
            )
        )

    products = session.exec(statement).all()

    return [
        ProductResponse(
            product_id=product.product_id,
            product_name=product.product_name,
            brand=product.brand,
            category=product.category,
            barcode=product.barcode,
        )
        for product in products
    ]


class ScanAnalyzeRequest(BaseModel):
    ingredients_text: str


class IngredientConflictWarning(BaseModel):
    severity: str
    product_a: str
    product_b: str
    conflicting_with: str = ""
    family_a: str = ""
    family_b: str = ""
    reason: str = ""
    message: str
    same_product: bool = False
    guidance: str = ""
    footer: str = ""
    am_item: str = ""
    pm_item: str = ""
    reviewed_by_expert: bool = False
    family_a_key: str = ""
    family_b_key: str = ""
    rule_id: str = ""
    slot_a: str = "unknown"
    slot_b: str = "unknown"
    already_separated: bool = False


class IngredientConflictBasicWarning(BaseModel):
    """Free/Standard tip card — no schedule guidance / how-to-fix text."""

    rule_id: str
    severity: str
    product_a: str
    product_b: str
    slot_a: str = "unknown"
    slot_b: str = "unknown"
    basic_message: str
    footer: str = ""


class GuidanceLookForItem(BaseModel):
    ingredient_type: str
    why: str


class ScanGuidance(BaseModel):
    """Educational 'what to look for' — never brands or product picks."""

    look_for: list[GuidanceLookForItem] = []
    watch_out: list[str] = []
    texture_tip: str = ""
    disclaimer: str = ""
    category: str = "general"
    # PROMPT 46 Part C — category why + next-step scan invite.
    why: str = ""
    scan_next: str = ""


class PersonalTriggerMatch(BaseModel):
    """PROMPT 55A — ingredient that matches a user-selected sensitivity trigger."""

    code: str
    ingredient: str


class ScanAnalyzeResponse(BaseModel):
    scan_id: int
    compatibility_score: float
    safety_score: int
    skin_type_compatibility: bool
    harmful_ingredients: list[HarmfulIngredient]
    medical_verdict: str
    # Legacy — always empty after PROMPT 26 (old APKs must not crash).
    recommended_alternatives: list[RecommendedAlternative] = []
    # Legacy alias some older clients may read.
    alternatives: list[RecommendedAlternative] = []
    # Deterministic educational guidance (computed on read; not Gemini).
    # Always present after PROMPT 39 — never null for completed scans.
    guidance: ScanGuidance | None = None
    natural_tip: str = ""
    from_cache: bool = False
    # False when analysis succeeded but persisting ScanHistory failed (PROMPT 39).
    saved: bool = True
    ingredient_conflicts: list[IngredientConflictWarning] = []
    # Free/Standard only; VIP keeps this empty. Old clients ignore the field.
    ingredient_conflicts_basic: list[IngredientConflictBasicWarning] = []
    detected_product_name: str = ""
    detected_brand: str = ""
    # PROMPT 41B — additive; old clients ignore.
    product_category: str = "unknown"
    display_name: str = ""
    # PROMPT 50 / SCAN-1 — report tier only (not ingredient provenance).
    # ingredients_from_photo | identity_only (web_validated scored reports use ingredients_from_photo).
    analysis_source: str = "ingredients_from_photo"
    # exact | lower | none
    confidence: str = "exact"
    # PROMPT 50B — additive; old clients ignore.
    ingredients_partial: bool = False
    found_ingredients: list[str] = []
    # PROMPT 50C — verified | unverified (additive).
    verification: str = "verified"
    # Dev/eval only when SCAN_EVAL_DEBUG=1 — never set in production.
    eval_debug: dict[str, Any] | None = None
    # PROMPT 55A — additive; empty when mode != specific or no matches.
    personal_trigger_matches: list[PersonalTriggerMatch] = []
    # PROMPT 55B — short personal note (additive; "" for no-verdict scans).
    personal_note: str = ""
    # SCAN-1 MAIN Part 5 — additive; old clients ignore.
    needs_single_product: bool = False
    retake_hint: str | None = None
    category_resolved: bool = False


# Wall-clock bound for a single /scan/analyze (OCR + lookup + Gemini).
SCAN_ANALYZE_TIMEOUT_SECONDS = 55.0


def _require_skin_profile(session: Session, user_id: int) -> SkinProfile:
    """تتحقق من وجود ملف بشرة للمستخدمة قبل استخدام الميزات الذكية."""
    skin_profile = session.exec(
        select(SkinProfile).where(SkinProfile.user_id == user_id)
    ).first()
    if skin_profile is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "يرجى إنشاء ملف بشرتك أولاً عبر مسار تعديل الملف الشخصي "
                "قبل استخدام هذه الميزة الذكية."
            ),
        )
    return skin_profile


def _find_cached_scan(
    session: Session,
    ingredients_hash: str,
    skin_type: str,
) -> ScanHistory | None:
    """Cross-user analysis cache for photo/OBF lists only.

    SCAN-1 Decision 2: never read rows whose ingredients came from web_search
    or model_knowledge — a web/grounded result for one girl must not be served
    to another.
    """
    return session.exec(
        select(ScanHistory)
        .where(ScanHistory.ingredients_hash == ingredients_hash)
        .where(ScanHistory.skin_type == skin_type)
        .where(ScanHistory.medical_verdict != "")
        .where(ScanHistory.natural_tip != "")
        .where(
            (ScanHistory.ingredients_source.is_(None))
            | (
                ScanHistory.ingredients_source.notin_(
                    ["web_search", "model_knowledge"]
                )
            )
        )
        .order_by(ScanHistory.scan_date.desc())
    ).first()


# Sentinel: analysis dicts from before PROMPT 30A omit product_category → keep NULL.
_SCAN_CATEGORY_ABSENT = object()


def _save_scan_result(
    session: Session,
    *,
    user_id: int,
    ingredients_text: str,
    skin_type: str,
    ingredients_hash: str,
    analysis: dict,
    ingredient_conflicts: list | None = None,
    detected_brand: str = "",
    detected_product_name: str = "",
    ingredients_source: str = "label",
    analysis_source: str = "ingredients_from_photo",
) -> ScanHistory:
    from ai_service import coerce_product_category

    compatibility_score = analysis["safety_score"] / 10.0
    conflict_rows: list[dict] = []
    for item in ingredient_conflicts or []:
        if isinstance(item, IngredientConflictWarning):
            conflict_rows.append(item.model_dump())
        elif isinstance(item, dict):
            conflict_rows.append(item)
    # Only persist when the compact analysis included the field (legacy payloads → NULL).
    raw_cat = analysis.get("product_category", _SCAN_CATEGORY_ABSENT)
    product_category = (
        None
        if raw_cat is _SCAN_CATEGORY_ABSENT
        else coerce_product_category(
            raw_cat if isinstance(raw_cat, str) else None
        )
    )
    brand = (detected_brand or analysis.get("detected_brand") or "").strip() or None
    pname = (
        detected_product_name or analysis.get("detected_product_name") or ""
    ).strip() or None
    src = (ingredients_source or "").strip().lower()
    # SCAN-1 Decision 2: web-derived lists live only inside the request —
    # never persist the list (or a shareable hash) on ScanHistory.
    if src == "web_search":
        persist_text = ""
        persist_hash = f"web-ephemeral:{user_id}:{ingredients_hash[:16]}"
    else:
        persist_text = normalize_ingredients(ingredients_text)
        persist_hash = ingredients_hash
    scan = ScanHistory(
        user_id=user_id,
        ingredients_text=persist_text,
        skin_type=skin_type.strip().lower(),
        ingredients_hash=persist_hash,
        compatibility_score=compatibility_score,
        safety_score=analysis["safety_score"],
        skin_type_compatibility=analysis["skin_type_compatibility"],
        harmful_ingredients=analysis["harmful_ingredients"],
        medical_verdict=analysis["medical_verdict"],
        # PROMPT 26: stop writing alternatives; keep column for legacy rows.
        recommended_alternatives=[],
        natural_tip=(analysis.get("natural_tip") or "").strip(),
        ingredient_conflicts=conflict_rows,
        product_category=product_category,
        product_brand=brand,
        product_name=pname,
        ingredients_source=(ingredients_source or None),
        analysis_source=(analysis_source or None),
    )
    session.add(scan)
    session.commit()
    session.refresh(scan)
    return scan


def _persist_scan_conflicts(
    session: Session,
    scan: ScanHistory,
    conflicts: list[IngredientConflictWarning],
) -> None:
    """Attach usage-guidance cards to the saved scan for history reopen."""
    scan.ingredient_conflicts = [c.model_dump() for c in conflicts]
    session.add(scan)
    session.commit()
    session.refresh(scan)


def _user_is_vip(session: Session, user_id: int) -> bool:
    user = session.get(User, user_id)
    if user is None:
        return False
    return effective_tier(user) == "vip"


# Backward-compatible aliases
_user_is_luxury = _user_is_vip


def _require_vip_subscription(session: Session, user_id: int) -> None:
    user = session.get(User, user_id)
    if user is None or effective_tier(user) != "vip":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": FEATURE_LOCKED_CODE,
                "feature": "ingredient_conflict",
                "required_tier": "vip",
                "message": FEATURE_LOCKED_CODE,
            },
        )


_require_luxury_subscription = _require_vip_subscription


def _match_scan_by_product_name(
    history: list[ScanHistory], name: str
) -> ScanHistory | None:
    name_l = (name or "").strip().lower()
    if not name_l:
        return None
    for scan in history:
        label = _scan_product_label(scan.ingredients_text).lower()
        if name_l in label or label in name_l:
            return scan
    return None


def _infer_routine_slot(
    name: str, morning_steps: list[str], night_steps: list[str]
) -> str:
    """Best-effort AM/PM from step text that mentions the product name."""
    name_l = (name or "").strip().lower()
    if not name_l:
        return "unknown"
    in_am = any(name_l in (s or "").lower() for s in morning_steps or [])
    in_pm = any(name_l in (s or "").lower() for s in night_steps or [])
    if in_am and in_pm:
        return "both"
    if in_am:
        return "am"
    if in_pm:
        return "pm"
    return "unknown"


def _routine_candidate_names(
    session: Session, user_id: int
) -> tuple[list[str], list[str], list[str]]:
    """Return (candidate_names, morning_steps, night_steps) from UserLatestRoutine."""
    row = session.exec(
        select(UserLatestRoutine).where(UserLatestRoutine.user_id == user_id)
    ).first()
    if row is None:
        return [], [], []
    names = [str(n).strip() for n in (row.product_names or []) if str(n).strip()]
    morning = list(row.morning_steps or [])
    night = list(row.night_steps or [])
    if not names and not morning and not night:
        return [], [], []

    candidates = list(names)
    for step in morning + night:
        for name in names:
            if name.lower() in (step or "").lower() and name not in candidates:
                candidates.append(name)
    return candidates, morning, night


def _saved_routine_products_for_conflicts(
    session: Session, user_id: int
) -> tuple[list[dict[str, Any]], dict[str, str], list[str]]:
    """Resolve UserLatestRoutine product names → INCI via ScanHistory + slots.

    Returns (products, routine_slots, skipped_names). Products without
    resolvable INCI are listed in skipped_names (row stores names/steps only).
    """
    candidates, morning, night = _routine_candidate_names(session, user_id)
    if not candidates:
        return [], {}, []

    history = session.exec(
        select(ScanHistory)
        .where(ScanHistory.user_id == user_id)
        .order_by(ScanHistory.scan_date.desc())
    ).all()

    products: list[dict[str, Any]] = []
    slots: dict[str, str] = {}
    skipped: list[str] = []
    seen: set[str] = set()
    for name in candidates:
        key = name.casefold()
        if key in seen:
            continue
        seen.add(key)
        match = _match_scan_by_product_name(list(history), name)
        if match is None or not (match.ingredients_text or "").strip():
            skipped.append(name)
            continue
        products.append(
            {
                "name": name,
                "ingredients_text": match.ingredients_text,
            }
        )
        slots[name] = _infer_routine_slot(name, morning, night)
    return products, slots, skipped


def _resolve_conflict_check_products(
    session: Session,
    user_id: int,
    payload_products: list[Any],
    *,
    include_scan_history: bool = False,
) -> tuple[list[dict[str, Any]], dict[str, str], list[str]]:
    """Build the check set with honest coverage.

    Products need real INCI (request body or ScanHistory name match). Name-only
    / empty ingredients are skipped, not fake-checked. Routine names without
    INCI are also reported in skipped_names.
    """
    history = list(
        session.exec(
            select(ScanHistory)
            .where(ScanHistory.user_id == user_id)
            .order_by(ScanHistory.scan_date.desc())
        ).all()
    )
    routine_products, slots, routine_skipped = _saved_routine_products_for_conflicts(
        session, user_id
    )

    products: list[dict[str, Any]] = []
    skipped: list[str] = []
    seen: set[str] = set()
    routine_slots: dict[str, str] = {}

    def _remember_slot(name: str) -> None:
        for rname, slot in slots.items():
            if name.lower() == rname.lower():
                routine_slots[name] = slot
                return

    for item in payload_products:
        name = (getattr(item, "name", None) or "").strip() or "Product"
        key = name.casefold()
        raw_inci = (getattr(item, "ingredients_text", None) or "").strip()
        # Older clients sent the product name when INCI was missing — treat as absent.
        inci = raw_inci
        if not inci or inci.casefold() == key:
            match = _match_scan_by_product_name(history, name)
            inci = (match.ingredients_text or "").strip() if match else ""
        if not inci:
            if key not in seen:
                skipped.append(name)
                seen.add(key)
            continue
        if key in seen:
            continue
        seen.add(key)
        products.append({"name": name, "ingredients_text": inci})
        _remember_slot(name)

    # Routine products with INCI that were not in the request stay out of the
    # check set (input contract), but names without INCI are still reported.
    for name in routine_skipped:
        key = name.casefold()
        if key in seen:
            continue
        skipped.append(name)
        seen.add(key)

    if include_scan_history:
        for scan in history[:15]:
            label = _scan_product_label(scan.ingredients_text)
            key = label.lower()
            if key in seen:
                continue
            inci = (scan.ingredients_text or "").strip()
            if not inci:
                continue
            products.append({"name": label, "ingredients_text": inci})
            seen.add(key)
            if label in slots:
                routine_slots[label] = slots[label]

    return products, routine_slots, skipped


def _tier_conflict_payload(
    user: User | None,
    full: list[IngredientConflictWarning],
    *,
    language: str = "ar",
) -> tuple[list[IngredientConflictWarning], list[IngredientConflictBasicWarning]]:
    """VIP → full list; Free/Standard → empty full + basic derived on read."""
    if user is not None and effective_tier(user) == "vip":
        return full, []
    basic_raw = to_basic_conflicts(
        [c.model_dump() for c in full],
        language=language,
    )
    basic = [IngredientConflictBasicWarning.model_validate(item) for item in basic_raw]
    return [], basic


def _conflicts_for_candidate_vs_history(
    session: Session,
    *,
    user_id: int,
    candidate_name: str,
    candidate_ingredients: str,
    language: str,
    exclude_scan_id: int | None = None,
) -> list[IngredientConflictWarning]:
    products: list[dict[str, Any]] = [
        {
            "name": candidate_name,
            "ingredients_text": candidate_ingredients,
        }
    ]
    routine_slots: dict[str, str] = {}
    existing_names = {candidate_name.lower()}

    routine_products, slots, _skipped = _saved_routine_products_for_conflicts(
        session, user_id
    )
    for item in routine_products:
        name = str(item.get("name") or "")
        if not name or name.lower() in existing_names:
            # Still attach slot if candidate is already in her routine.
            if name and name.lower() == candidate_name.lower() and name in slots:
                routine_slots[candidate_name] = slots[name]
            continue
        products.append(item)
        existing_names.add(name.lower())
        if name in slots:
            routine_slots[name] = slots[name]

    scans = session.exec(
        select(ScanHistory)
        .where(ScanHistory.user_id == user_id)
        .order_by(ScanHistory.scan_date.desc())
    ).all()
    for scan in scans:
        if exclude_scan_id is not None and scan.scan_id == exclude_scan_id:
            continue
        label = _scan_product_label(scan.ingredients_text)
        if label.lower() in existing_names:
            continue
        products.append(
            {
                "name": label,
                "ingredients_text": scan.ingredients_text,
            }
        )
        existing_names.add(label.lower())
        if len(products) >= 12:
            break

    raw = conflict_checker_service.check_products(
        products,
        language=language,
        routine_slots=routine_slots or None,
    )
    # Keep warnings that involve the candidate product.
    filtered = [
        item
        for item in raw
        if item.get("product_a") == candidate_name
        or item.get("product_b") == candidate_name
        or item.get("same_product")
    ]
    return [IngredientConflictWarning.model_validate(item) for item in filtered]


def _personalize_scan_text(text: str, user_name: str) -> str:
    """Scan verdicts/tips are cached and reused across users (shared by
    ingredients+skin_type), so Gemini writes NAME_PLACEHOLDER instead of a
    real name. Swap it here for the CURRENT requesting user's first name so
    each user sees her own name, never someone else's."""
    raw = text or ""
    if NAME_PLACEHOLDER not in raw:
        return raw

    name = (user_name or "").strip()
    if name:
        return raw.replace(NAME_PLACEHOLDER, name)

    # No name on hand (edge case) — drop the vocative gracefully instead of
    # leaking the raw placeholder token to the user.
    cleaned = raw.replace(f"يا {NAME_PLACEHOLDER}", "").replace(NAME_PLACEHOLDER, "")
    return " ".join(cleaned.split())


def _latest_face_concerns(session: Session, user_id: int) -> list[str]:
    from lib.services.concern_normalize import normalize_concerns

    row = session.exec(
        select(FaceScan)
        .where(FaceScan.user_id == user_id)
        .order_by(FaceScan.scan_date.desc())
    ).first()
    if row is None:
        return []
    return normalize_concerns(list(row.concerns or []))


def _guidance_for_scan(
    *,
    skin_type: str | None,
    concerns: list[str] | None,
    harmful_ingredients: list | None,
    sensitivity_level: str | None = None,
    sensitivity_mode: str | None = None,
    sensitivity_triggers: list[str] | None = None,
    language: str = "ar",
    category: str = "general",
) -> ScanGuidance:
    allergies: list[str] = []
    from lib.services.sensitivity_profile import read_profile_sensitivity

    mode = (sensitivity_mode or "").strip().lower()
    triggers = list(sensitivity_triggers or [])
    if not mode:
        # Derive from legacy level when callers only pass sensitivity_level.
        from types import SimpleNamespace

        mode, triggers, _ = read_profile_sensitivity(
            SimpleNamespace(
                sensitivity_mode=None,
                sensitivity_triggers=None,
                sensitivity_level=sensitivity_level,
            )
        )
    if mode == "all":
        allergies = (
            ["حساسية عالية مسجّلة في ملفكِ"]
            if (language or "ar").lower().startswith("ar")
            else ["high sensitivity listed on your profile"]
        )
    elif mode == "specific" and triggers:
        label = {
            "fragrance": ("العطور", "fragrance"),
            "vitamin_c": ("فيتامين C", "vitamin C"),
            "retinoids": ("الريتينول", "retinol"),
            "acids": ("أحماض التقشير", "exfoliating acids"),
            "essential_oils": ("الزيوت العطرية", "essential oils"),
        }
        ar = (language or "ar").lower().startswith("ar")
        for code in triggers:
            pair = label.get(code)
            if not pair:
                continue
            allergies.append(
                f"محدّد في ملفكِ: {pair[0]}" if ar else f"listed on your profile: {pair[1]}"
            )
    raw = build_scan_guidance(
        skin_type=skin_type,
        concerns=concerns,
        harmful_ingredients=harmful_ingredients,
        allergies=allergies,
        category=category,
        language=language,
    )
    return ScanGuidance(
        look_for=[
            GuidanceLookForItem(
                ingredient_type=str(item.get("ingredient_type") or ""),
                why=str(item.get("why") or ""),
            )
            for item in (raw.get("look_for") or [])
            if isinstance(item, dict)
        ],
        watch_out=[str(w) for w in (raw.get("watch_out") or [])],
        texture_tip=str(raw.get("texture_tip") or ""),
        disclaimer=str(raw.get("disclaimer") or ""),
        category=str(raw.get("category") or "general"),
        why=str(raw.get("why") or ""),
        scan_next=str(raw.get("scan_next") or ""),
    )


def _scan_error_language(language: str | None, user: User | None = None) -> str:
    """Prefer explicit form/body language; else middleware query/Accept-Language."""
    if language and str(language).strip():
        return resolve_request_language(language, user)
    from lib.services.api_errors import current_error_language

    return current_error_language()


def _raise_scan_error(
    status_code: int,
    code: str,
    *,
    language: str,
    skin_type: str | None,
    concerns: list[str] | None,
    sensitivity_level: str | None = None,
    gemini_status: str | None = None,
) -> None:
    """Raise scan api_error with additive generic guidance (PROMPT 46B)."""
    # PROMPT 50/50C — log stable codes only (no keys, image bytes, or user text).
    logger.info(
        "scan_analyze_error code=%s status=%s gemini_status=%s",
        code,
        status_code,
        gemini_status or "",
    )
    guidance = _guidance_for_scan(
        skin_type=skin_type,
        concerns=concerns,
        harmful_ingredients=None,
        sensitivity_level=sensitivity_level,
        language=language,
        category="general",
    )
    raise api_error(
        status_code,
        code,
        language=language,
        extra={"guidance": guidance.model_dump()},
    )


def _lookup_notice_for_language(language: str) -> str:
    """SCAN-1: web/name-lookup provenance is internal-only — no client notice."""
    _ = language
    return ""


def _identity_only_notice(language: str) -> str:
    # SCAN-1 MAIN Decision 3: neutral legacy text (no back-label photo request).
    if (language or "").strip().lower().startswith("ar"):
        return "مش قادرين نفحص المنتج ده دلوقتي. سجّلناه عشان نضيفه."
    return "We can't check this product right now. We've noted it so we can add it."


def _partial_list_notice(language: str) -> str:
    # Partial sets still get a normal report for clients; notice unused for scored paths.
    if (language or "").strip().lower().startswith("ar"):
        return "مش قادرين نفحص المنتج ده دلوقتي. سجّلناه عشان نضيفه."
    return "We can't check this product right now. We've noted it so we can add it."


def _unverified_list_notice(language: str) -> str:
    if (language or "").strip().lower().startswith("ar"):
        return "مش قادرين نفحص المنتج ده دلوقتي. سجّلناه عشان نضيفه."
    return "We can't check this product right now. We've noted it so we can add it."


def _notice_for_key(key: str, language: str, ingredients_source: str = "") -> str:
    _ = ingredients_source  # provenance stays internal (SCAN-1)
    if key == "identity":
        return _identity_only_notice(language)
    if key == "partial":
        return _partial_list_notice(language)
    if key == "unverified":
        return _unverified_list_notice(language)
    if key == "lookup":
        return ""  # web_validated / name lookup → normal report, no client notice
    return ""


def _append_obf_attribution(notice: str, ingredients_source: str) -> str:
    if (ingredients_source or "").strip().lower() != "open_beauty_facts":
        return notice
    if OBF_ATTRIBUTION in (notice or ""):
        return notice
    base = (notice or "").strip()
    return f"{base} {OBF_ATTRIBUTION}".strip() if base else OBF_ATTRIBUTION


def _analysis_honesty(
    *,
    ingredients_source: str,
    language: str,
) -> tuple[str, str, str]:
    """Return (analysis_source, confidence, lookup_notice).

    SCAN-1: web/OBF validated lists are served as a normal photo-tier report
    to clients (no provenance notice). Internal DB still stores the real source.
    """
    _ = language
    src = (ingredients_source or "label").strip().lower()
    if src in {"", "label", "open_beauty_facts", "web_search", "local_catalog"}:
        return "ingredients_from_photo", "exact", ""
    return "ingredients_from_photo", "exact", ""


def _eval_debug_enabled() -> bool:
    return (os.environ.get("SCAN_EVAL_DEBUG") or "").strip().lower() in {
        "1",
        "true",
        "yes",
    }


def _build_scan_response(
    scan: ScanHistory,
    from_cache: bool,
    *,
    ingredient_conflicts: list[IngredientConflictWarning] | None = None,
    ingredient_conflicts_basic: list[IngredientConflictBasicWarning] | None = None,
    ingredients_source: str = "label",
    ingredients_source_label: str = "",
    detected_product_name: str = "",
    detected_brand: str = "",
    user_name: str = "",
    guidance: ScanGuidance | None = None,
    saved: bool = True,
    language: str = "ar",
    analysis_source: str = "ingredients_from_photo",
    confidence: str = "exact",
    lookup_notice: str = "",
    ingredients_partial: bool = False,
    found_ingredients: list[str] | None = None,
    verification: str = "verified",
    grounding_host: str = "",
    eval_debug: dict[str, Any] | None = None,
    product_category_override: str | None = None,
    personal_trigger_matches: list[PersonalTriggerMatch] | None = None,
    personal_note: str | None = None,
    sensitivity_mode: str | None = None,
    sensitivity_triggers: list[str] | None = None,
) -> ScanAnalyzeResponse:
    from ai_service import coerce_product_category
    from lib.services.personal_note import personal_note_for_scan
    from lib.services.scan_display import build_display_name, resolve_scan_category
    from lib.services.skin_type_labels import (
        neutralize_flag_text,
        neutralize_skin_type_labels,
    )

    brand = (detected_brand or getattr(scan, "product_brand", None) or "").strip()
    pname = (
        detected_product_name or getattr(scan, "product_name", None) or ""
    ).strip()
    category = resolve_scan_category(
        product_category=product_category_override
        or getattr(scan, "product_category", None),
        brand=brand,
        product_name=pname,
        ingredients_text=scan.ingredients_text,
    )
    display = build_display_name(
        brand=brand,
        product_name=pname,
        custom_display_name=getattr(scan, "custom_display_name", None),
        category=category,
        ingredients_text=scan.ingredients_text,
        language=language,
    )
    found = (
        list(found_ingredients)
        if found_ingredients is not None
        else list_ingredients(scan.ingredients_text or "")
    )
    # PROMPT 55B — note: given (from analysis) or computed from stored scan facts.
    if personal_note is None:
        personal_note = personal_note_for_scan(
            scan,
            lang=language,
            mode=sensitivity_mode or "none",
            triggers=sensitivity_triggers,
            personal_trigger_matches=(
                [m.model_dump() for m in personal_trigger_matches]
                if personal_trigger_matches is not None
                else None
            ),
        )
    # PROMPT 55B — report prose never carries skin-type labels (names untouched).
    # PROMPT 26: never return stored alternatives — old APKs get [].
    return ScanAnalyzeResponse(
        scan_id=scan.scan_id or 0,
        compatibility_score=scan.compatibility_score,
        safety_score=scan.safety_score,
        skin_type_compatibility=scan.skin_type_compatibility,
        harmful_ingredients=[
            neutralize_flag_text(f, language) for f in (scan.harmful_ingredients or [])
        ],
        medical_verdict=neutralize_skin_type_labels(
            _personalize_scan_text(scan.medical_verdict, user_name), language
        ),
        recommended_alternatives=[],
        alternatives=[],
        guidance=guidance,
        natural_tip=neutralize_skin_type_labels(
            _personalize_scan_text(getattr(scan, "natural_tip", "") or "", user_name),
            language,
        ),
        from_cache=from_cache,
        saved=saved,
        ingredient_conflicts=ingredient_conflicts or [],
        ingredient_conflicts_basic=ingredient_conflicts_basic or [],
        detected_product_name=pname,
        detected_brand=brand,
        product_category=coerce_product_category(category),
        display_name=display,
        analysis_source=analysis_source or "ingredients_from_photo",
        confidence=confidence or "exact",
        ingredients_partial=bool(ingredients_partial),
        found_ingredients=found,
        verification=(verification or "verified"),
        eval_debug=eval_debug,
        personal_trigger_matches=list(personal_trigger_matches or []),
        personal_note=neutralize_skin_type_labels(personal_note or "", language),
    )


def _ephemeral_scan_from_analysis(
    *,
    user_id: int,
    ingredients_text: str,
    skin_type: str,
    ingredients_hash: str,
    analysis: dict,
) -> ScanHistory:
    """In-memory ScanHistory when DB persist fails (PROMPT 39)."""
    compatibility_score = float(analysis.get("safety_score") or 0) / 10.0
    return ScanHistory(
        scan_id=0,
        user_id=user_id,
        ingredients_text=ingredients_text,
        skin_type=skin_type,
        ingredients_hash=ingredients_hash,
        compatibility_score=compatibility_score,
        safety_score=int(analysis.get("safety_score") or 0),
        skin_type_compatibility=bool(analysis.get("skin_type_compatibility")),
        harmful_ingredients=analysis.get("harmful_ingredients") or [],
        medical_verdict=str(analysis.get("medical_verdict") or ""),
        natural_tip=str(analysis.get("natural_tip") or ""),
        recommended_alternatives=[],
        ingredient_conflicts=[],
        product_category=analysis.get("product_category"),
    )


async def _analyze_ingredients_with_retry(
    *args: Any,
    **kwargs: Any,
) -> dict:
    """Call analyze_ingredients off-thread; retry once on invalid JSON."""
    last_exc: BaseException | None = None
    for attempt in range(2):
        try:
            return await asyncio.to_thread(analyze_ingredients, *args, **kwargs)
        except (json.JSONDecodeError, ValueError) as exc:
            last_exc = exc
            logger.warning(
                "scan analyze_ingredients invalid JSON (attempt %s): %s",
                attempt + 1,
                exc,
            )
            if attempt == 0:
                continue
            raise
        except Exception:
            raise
    assert last_exc is not None
    raise last_exc


@app.post("/scan/analyze", response_model=ScanAnalyzeResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("10/minute", key_func=user_or_ip_key)
async def analyze_scan(
    request: Request,
    user_id: int = Depends(get_current_user_id),
    session: Session = Depends(get_session),
    image: UploadFile | None = File(None),
    language: str | None = Form(default=None),
):
    """SCAN-1 — photograph-only. Typed/pasted ingredients_text is not accepted."""
    _scan_t0 = time.perf_counter()
    _scan_event_calls: list[dict[str, Any]] = []
    _scan_event_layer = "none"
    _scan_event_basis = "none"

    def _emit_scan_event(
        outcome: str,
        *,
        layer: str | None = None,
        ingredient_basis: str | None = None,
        product_id: int | None = None,
        country: str = "",
    ) -> None:
        try:
            record_scan_event(
                session,
                user_id=user_id,
                country=country
                or (getattr(user, "country", None) if user is not None else "")
                or "",
                outcome=outcome,
                layer=layer if layer is not None else _scan_event_layer,
                ingredient_basis=ingredient_basis
                if ingredient_basis is not None
                else _scan_event_basis,
                calls=_scan_event_calls,
                latency_ms=int((time.perf_counter() - _scan_t0) * 1000),
                product_id=product_id,
            )
        except Exception:
            logger.exception("scan_event emit failed (non-fatal)")

    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="User not found.")
    try:
        enforce_feature_access(session, user, "product_scan", consume=False)
    except HTTPException as exc:
        if exc.status_code in (403, 429):
            _emit_scan_event("quota_denied", layer="none", ingredient_basis="none")
        raise

    skin_profile = _require_skin_profile(session, user_id)

    if image is None:
        lang = _scan_error_language(language, user)
        _emit_scan_event("error", layer="none", ingredient_basis="none")
        _raise_scan_error(
            status.HTTP_400_BAD_REQUEST,
            "needs_back_label",
            language=lang,
            skin_type=getattr(skin_profile, "skin_type", None),
            concerns=_latest_face_concerns(session, user_id),
            sensitivity_level=getattr(skin_profile, "sensitivity_level", None),
        )

    resolved_ingredients = ""
    ingredients_source = "label"
    ingredients_source_label = ""
    detected_product_name = ""
    detected_brand = ""
    grounding_host = ""
    has_identity = False
    lookup_debug_steps: list[dict[str, Any]] = []
    ocr_debug: dict[str, Any] | None = None
    timing_debug: dict[str, float] = {}
    # PROMPT 50 — one wall-clock budget for OCR + lookup + analyze.
    scan_deadline = time.monotonic() + float(SCAN_ANALYZE_TIMEOUT_SECONDS)

    def _scan_remaining() -> float:
        return max(1.0, scan_deadline - time.monotonic())

    def _pack_eval_debug() -> dict[str, Any] | None:
        if not _eval_debug_enabled():
            return None
        return {
            "ocr": ocr_debug,
            "lookup_steps": list(lookup_debug_steps),
            "timing_s": dict(timing_debug),
        }

    if image is not None:
        image_bytes = await image.read()
        if not image_bytes:
            lang = _scan_error_language(language, user)
            _emit_scan_event("error", layer="none", ingredient_basis="none")
            _raise_scan_error(
                status.HTTP_400_BAD_REQUEST,
                "empty_image",
                language=lang,
                skin_type=getattr(skin_profile, "skin_type", None),
                concerns=_latest_face_concerns(session, user_id),
                sensitivity_level=getattr(skin_profile, "sensitivity_level", None),
            )
        _enforce_max_image_size(image_bytes)
        mime_type = image.content_type or "image/jpeg"
        try:
            # Runs Gemini's blocking SDK call off the event loop so one slow
            # scan doesn't stall every other request being served.
            # PROMPT 50C — bounded retries for 429/503/timeout inside e2e budget.
            def _ocr_with_retries():
                return sync_call_with_gemini_retries(
                    lambda: extract_package_from_image(image_bytes, mime_type),
                    deadline_monotonic=scan_deadline,
                    operation="scan_ocr",
                )

            _t_ocr = time.perf_counter()
            ocr = await asyncio.wait_for(
                asyncio.to_thread(_ocr_with_retries),
                timeout=_scan_remaining(),
            )
            timing_debug["ocr"] = round(time.perf_counter() - _t_ocr, 3)
        except asyncio.TimeoutError:
            lang = _scan_error_language(language, user)
            logger.warning("scan OCR timed out (e2e budget)")
            _emit_scan_event("error", layer="none", ingredient_basis="none")
            _raise_scan_error(
                status.HTTP_504_GATEWAY_TIMEOUT,
                "scan_timeout",
                language=lang,
                skin_type=getattr(skin_profile, "skin_type", None),
                concerns=_latest_face_concerns(session, user_id),
                sensitivity_level=getattr(skin_profile, "sensitivity_level", None),
                gemini_status="DEADLINE_EXCEEDED",
            )
        except Exception as exc:
            info = classify_gemini_error(exc)
            logger.warning(
                "scan OCR failed type=%s gemini_status=%s http=%s",
                type(exc).__name__,
                info.google_status,
                info.http_status,
            )
            lang = _scan_error_language(language, user)
            # Always server_busy for Gemini upstream failures — never "bad photo".
            _emit_scan_event("error", layer="none", ingredient_basis="none")
            _raise_scan_error(
                status.HTTP_502_BAD_GATEWAY,
                "server_busy",
                language=lang,
                skin_type=getattr(skin_profile, "skin_type", None),
                concerns=_latest_face_concerns(session, user_id),
                sensitivity_level=getattr(skin_profile, "sensitivity_level", None),
                gemini_status=info.google_status,
            )

        detected_product_name = (ocr.product_name or "").strip()
        detected_brand = (ocr.brand or "").strip()
        # PROMPT 50 — reject marketing slogans masquerading as INCI so lookup runs.
        resolved_ingredients = usable_inci_from_photo(
            (ocr.ingredients_text or "").strip()
        )
        if resolved_ingredients:
            _scan_event_layer = "photo_list"
            _scan_event_basis = "full"
            # Keep product label in the stored blob (same shape as lookup hits)
            # so conflict matching / already_separated see the OCR product name.
            header_bits = []
            if detected_product_name and detected_product_name.lower() != "unknown":
                header_bits.append(f"PRODUCT: {detected_product_name}")
            if detected_brand and detected_brand.lower() != "unknown":
                header_bits.append(f"BRAND: {detected_brand}")
            if header_bits:
                resolved_ingredients = (
                    "\n".join(header_bits) + f"\nINGREDIENTS: {resolved_ingredients}"
                )
        if _eval_debug_enabled():
            raw_ing = (ocr.ingredients_text or "").strip()
            candidate_tokens = [
                p.strip() for p in raw_ing.replace("\n", ",").split(",") if p.strip()
            ]
            blob = f"{detected_brand} {detected_product_name} {raw_ing}"
            has_ar = any("\u0600" <= ch <= "\u06ff" for ch in blob)
            has_lat = any("a" <= ch.lower() <= "z" for ch in blob if ch.isalpha())
            if has_ar and has_lat:
                ocr_lang = "mixed"
            elif has_ar:
                ocr_lang = "ar"
            elif has_lat:
                ocr_lang = "en"
            else:
                ocr_lang = "unknown"
            ocr_debug = {
                "brand": detected_brand or None,
                "name": detected_product_name or None,
                "product_type": None,  # OCR schema has no product_type field
                "language": ocr_lang,
                "ingredient_candidate_token_count": len(candidate_tokens),
                "ingredient_count_from_photo": len(list_ingredients(raw_ing)),
                "usable_inci": bool(resolved_ingredients),
                "image_unclear": bool(getattr(ocr, "image_unclear", False)),
            }

        # Front-of-pack (or unreadable INCI): SCAN-1 ladder
        # catalog → OBF → web_search → photo list → printed info → none.
        has_identity = any(
            part and part.lower() != "unknown"
            for part in (detected_product_name, detected_brand)
        )
        from lib.services.product_identity import (
            ProductIdentity,
            is_unreadable,
            needs_single_product,
            resolve_category_chain,
        )

        ident_preview = ProductIdentity(
            brand_name=detected_brand
            if detected_brand and detected_brand.lower() != "unknown"
            else "",
            product_name=detected_product_name
            if detected_product_name and detected_product_name.lower() != "unknown"
            else "",
            extracted_inci_text=resolved_ingredients or "",
            image_quality="blurry" if getattr(ocr, "image_unclear", False) else "ok",
            distinct_product_count=int(
                getattr(ocr, "distinct_product_count", 1) or 1
            ),
        )
        if needs_single_product(ident_preview):
            lang = _scan_error_language(language, user)
            _emit_scan_event(
                "needs_single_product", layer="none", ingredient_basis="none"
            )
            _raise_scan_error(
                status.HTTP_400_BAD_REQUEST,
                "needs_back_label",
                language=lang,
                skin_type=getattr(skin_profile, "skin_type", None),
                concerns=_latest_face_concerns(session, user_id),
                sensitivity_level=getattr(skin_profile, "sensitivity_level", None),
            )
        if is_unreadable(ident_preview) and not resolved_ingredients:
            lang = _scan_error_language(language, user)
            _emit_scan_event("unreadable", layer="none", ingredient_basis="none")
            # FINISH-2 old-wire: origin/main used needs_better_photo here.
            _raise_scan_error(
                status.HTTP_400_BAD_REQUEST,
                "needs_better_photo",
                language=lang,
                skin_type=getattr(skin_profile, "skin_type", None),
                concerns=_latest_face_concerns(session, user_id),
                sensitivity_level=getattr(skin_profile, "sensitivity_level", None),
            )

        if not resolved_ingredients and has_identity:
            logger.info(
                "scan_lookup start has_brand=%s has_name=%s",
                bool(detected_brand and detected_brand.lower() != "unknown"),
                bool(
                    detected_product_name
                    and detected_product_name.lower() != "unknown"
                ),
            )

            # FIX-3: keep OCR claims/variant/category for printed-info + estimate.
            if hasattr(ocr, "to_identity"):
                ident = ocr.to_identity()
            else:
                from lib.services.product_identity import ProductClaim

                claim_objs = []
                for c in getattr(ocr, "claims", None) or []:
                    if isinstance(c, ProductClaim):
                        claim_objs.append(c)
                    elif isinstance(c, dict):
                        kind = str(c.get("kind") or "other")
                        if kind not in {
                            "active",
                            "free_from",
                            "percentage",
                            "other",
                        }:
                            kind = "other"
                        claim_objs.append(
                            ProductClaim(
                                kind=kind,  # type: ignore[arg-type]
                                text=str(c.get("text") or ""),
                            )
                        )
                ident = ProductIdentity(
                    brand_name="",
                    product_name="",
                    variant=str(getattr(ocr, "variant", "") or ""),
                    claims=claim_objs,
                    image_quality="ok",
                    distinct_product_count=1,
                )
            if detected_brand and detected_brand.lower() == "unknown":
                ident.brand_name = ""
            elif detected_brand:
                ident.brand_name = detected_brand
            if detected_product_name and detected_product_name.lower() == "unknown":
                ident.product_name = ""
            elif detected_product_name:
                ident.product_name = detected_product_name
            # Front-of-pack lookup: usable INCI already handled above.
            ident.extracted_inci_text = ""
            ident.image_quality = (
                "blurry" if getattr(ocr, "image_unclear", False) else "ok"
            )
            ident.distinct_product_count = int(
                getattr(ocr, "distinct_product_count", 1) or 1
            )
            cat, cat_src = resolve_category_chain(ident)
            ident.product_category = cat
            ident.category_source = cat_src


            def _do_lookup():
                from sqlmodel import Session as _SyncSession

                from database import engine as _engine

                with _SyncSession(_engine) as ladder_session:
                    return resolve_ingredients_by_product_identity(
                        detected_product_name,
                        detected_brand,
                        session=ladder_session,
                        debug_steps=lookup_debug_steps,
                        user_id=user_id,
                        identity=ident,
                    )

            try:
                _t_lookup = time.perf_counter()
                lookup = await asyncio.wait_for(
                    asyncio.to_thread(_do_lookup),
                    timeout=_scan_remaining(),
                )
                timing_debug["lookup"] = round(time.perf_counter() - _t_lookup, 3)
            except asyncio.TimeoutError:
                lang = _scan_error_language(language, user)
                logger.warning("scan lookup timed out (e2e budget)")
                _emit_scan_event("error", layer="none", ingredient_basis="none")
                _raise_scan_error(
                    status.HTTP_504_GATEWAY_TIMEOUT,
                    "scan_timeout",
                    language=lang,
                    skin_type=getattr(skin_profile, "skin_type", None),
                    concerns=_latest_face_concerns(session, user_id),
                    sensitivity_level=getattr(
                        skin_profile, "sensitivity_level", None
                    ),
                )
            grounding_host = ""
            lookup_hit = lookup is not None and (
                (lookup.ingredients_text or "").strip()
                or (getattr(lookup, "source", "") or "")
                in {"estimate", "estimate_low", "estimated_low"}
            )
            if lookup_hit:
                resolved_ingredients = (lookup.ingredients_text or "").strip()
                ingredients_source = lookup.source or "web_search"
                ingredients_source_label = lookup.source_label or lookup.source
                grounding_host = (
                    getattr(lookup, "grounding_host", "")
                    or host_from_url(getattr(lookup, "source_url", "") or "")
                )
                if ingredients_source == "web_search" and not getattr(
                    lookup, "grounding_host", ""
                ):
                    grounding_host = ""
                raw_src = (ingredients_source or "").strip().lower()
                result_basis = ""
                for step in lookup_debug_steps:
                    if step.get("step") == "ladder" and step.get("basis"):
                        result_basis = str(step.get("basis") or "")
                    if step.get("step") == "ladder" and step.get("warnings"):
                        for w in step.get("warnings") or []:
                            _scan_event_calls.append(
                                {
                                    "provider": "validator",
                                    "purpose": "warning",
                                    "model": "",
                                    "tokens_in": 0,
                                    "tokens_out": 0,
                                    "latency_ms": 0,
                                    "note": str(w),
                                }
                            )
                if raw_src in {"printed_info"}:
                    _scan_event_layer = "printed_info"
                    _scan_event_basis = "partial"
                elif raw_src in {"open_beauty_facts", "obf"}:
                    _scan_event_layer = "obf"
                    _scan_event_basis = "full"
                elif raw_src in {"web_search", "web_existing"}:
                    _scan_event_layer = "web_existing"
                    _scan_event_basis = "full"
                elif raw_src in {"local_catalog", "catalog"}:
                    _scan_event_layer = "catalog"
                    _scan_event_basis = "full"
                elif raw_src in {"photo_list", "label"}:
                    _scan_event_layer = "photo_list"
                    _scan_event_basis = "full"
                elif raw_src in {"estimate"}:
                    _scan_event_layer = "estimate"
                    _scan_event_basis = result_basis or "estimated"
                elif raw_src in {"estimate_low", "estimated_low"}:
                    _scan_event_layer = "estimate"
                    _scan_event_basis = "estimated_low"
                else:
                    _scan_event_layer = raw_src or "none"
                    _scan_event_basis = result_basis or "full"
                # Map ladder layer aliases for policy.
                if ingredients_source in {"printed_info", "photo_list", "label"}:
                    ingredients_source = "label"
                elif ingredients_source == "obf":
                    ingredients_source = "open_beauty_facts"
                elif ingredients_source in {"web_existing"}:
                    ingredients_source = "web_search"
                    grounding_host = grounding_host or "web"
                elif ingredients_source in {"estimate"}:
                    ingredients_source = "estimate"
                elif ingredients_source in {"estimate_low", "estimated_low"}:
                    ingredients_source = "estimate_low"
                logger.info(
                    "scan_lookup ok source=%s",
                    ingredients_source,
                )
                if lookup.product_name:
                    detected_product_name = lookup.product_name
                if lookup.brand:
                    detected_brand = lookup.brand
                header_bits = []
                if detected_product_name:
                    header_bits.append(f"PRODUCT: {detected_product_name}")
                if detected_brand:
                    header_bits.append(f"BRAND: {detected_brand}")
                if header_bits:
                    resolved_ingredients = (
                        "\n".join(header_bits)
                        + f"\nINGREDIENTS: {resolved_ingredients}"
                    )
            else:
                logger.info("scan_lookup miss")
    skin_type = skin_profile.skin_type.strip().lower()
    from lib.services.sensitivity_profile import read_profile_sensitivity

    sensitivity_mode, sensitivity_triggers, sensitivity_level = read_profile_sensitivity(
        skin_profile
    )
    response_language = resolve_request_language(language, user)
    face_concerns_early = _latest_face_concerns(session, user_id)

    if not resolved_ingredients:
        # PROMPT 50B — identified product, no ingredients → identity_only (2xx).
        if has_identity:
            from ai_service import coerce_product_category
            from lib.services.scan_display import resolve_scan_category

            category = coerce_product_category(
                resolve_scan_category(
                    product_category=None,
                    brand=detected_brand,
                    product_name=detected_product_name,
                    ingredients_text="",
                )
            )
            identity_blob = "\n".join(
                bit
                for bit in (
                    f"PRODUCT: {detected_product_name}"
                    if detected_product_name
                    else "",
                    f"BRAND: {detected_brand}" if detected_brand else "",
                    "INGREDIENTS:",
                )
                if bit
            )
            identity_hash = build_ingredients_hash(
                f"identity_only|{detected_brand}|{detected_product_name}",
                skin_type,
                "id",
                sensitivity_level,
            )
            notice = _identity_only_notice(response_language)
            analysis = {
                "safety_score": 0,
                "skin_type_compatibility": False,
                "harmful_ingredients": [],
                # +11 shows medical_verdict as report body — put notice here.
                "medical_verdict": notice,
                "recommended_alternatives": [],
                "natural_tip": "",
                "product_category": category,
            }
            saved = True
            try:
                scan = _save_scan_result(
                    session,
                    user_id=user_id,
                    ingredients_text=identity_blob,
                    skin_type=skin_type,
                    ingredients_hash=identity_hash,
                    analysis=analysis,
                    detected_brand=detected_brand,
                    detected_product_name=detected_product_name,
                    ingredients_source="none",
                    analysis_source="identity_only",
                )
            except Exception:
                logger.exception("identity_only save failed — ephemeral")
                saved = False
                scan = _ephemeral_scan_from_analysis(
                    user_id=user_id,
                    ingredients_text=identity_blob,
                    skin_type=skin_type,
                    ingredients_hash=identity_hash,
                    analysis=analysis,
                )
                scan.product_brand = detected_brand or None
                scan.product_name = detected_product_name or None
                scan.analysis_source = "identity_only"
            if saved:
                try:
                    run_in_award_session(
                        on_scan_success,
                        user_id=user_id,
                        ref_id=str(scan.scan_id or ""),
                    )
                except Exception:
                    logger.exception(
                        "points on identity_only scan failed (non-fatal)"
                    )
            guidance = _guidance_for_scan(
                skin_type=skin_type,
                concerns=face_concerns_early,
                harmful_ingredients=[],
                sensitivity_level=skin_profile.sensitivity_level,
                language=response_language,
                category=category,
            )
            _emit_scan_event("none", layer="none", ingredient_basis="none")
            return _build_scan_response(
                scan,
                from_cache=False,
                ingredients_source="none",
                ingredients_source_label="",
                detected_product_name=detected_product_name,
                detected_brand=detected_brand,
                user_name=first_name(user.full_name),
                guidance=guidance,
                saved=saved,
                language=response_language,
                analysis_source="identity_only",
                confidence="none",
                lookup_notice=notice,
                ingredients_partial=False,
                found_ingredients=[],
                verification="unverified",
                grounding_host="",
                eval_debug=_pack_eval_debug(),
                product_category_override=category,
            )

        lang = _scan_error_language(language, user)
        _emit_scan_event("unreadable", layer="none", ingredient_basis="none")
        # FINISH-2 old-wire: empty OCR / no identity → needs_better_photo
        # (same code origin/main emitted for this fixture path).
        _raise_scan_error(
            status.HTTP_400_BAD_REQUEST,
            "needs_better_photo",
            language=lang,
            skin_type=getattr(skin_profile, "skin_type", None),
            concerns=face_concerns_early,
            sensitivity_level=getattr(skin_profile, "sensitivity_level", None),
        )

    found_ings = list_ingredients(resolved_ingredients)
    tier = decide_ingredient_tier(
        ingredients_source=ingredients_source,
        ingredients_text=resolved_ingredients,
        grounding_host=grounding_host,
    )
    # SCAN-1 — scored web/OBF results are a normal report to clients (no provenance).
    if tier.allow_verdict:
        analysis_source, confidence, lookup_notice = _analysis_honesty(
            ingredients_source=ingredients_source,
            language=response_language,
        )
    else:
        analysis_source = tier.analysis_source
        confidence = tier.confidence
        lookup_notice = _notice_for_key(
            tier.notice_key, response_language, ingredients_source
        )
    ingredients_partial = tier.ingredients_partial
    verification = tier.verification
    user_country = getattr(user, "country", None) or "EG"
    # Keep Egyptian-dialect and MSA/English results in separate cache buckets so a
    # scan cached for one dialect never leaks into another user's different voice.
    dialect_bucket = (
        "eg" if _normalize_country_code(user_country) == "EG" else "msa"
    ) if response_language == "ar" else "en"
    ingredients_hash = build_ingredients_hash(
        resolved_ingredients,
        skin_type,
        dialect_bucket,
        sensitivity_level,
    )
    # PROMPT 26/30F: product picks removed; smart_alternatives is deprecated
    # and unused here (policy retained in tier_gate.py without call sites).

    face_concerns = _latest_face_concerns(session, user_id)

    cached_scan = None
    # SCAN-1 Decision 2: never read/write cross-user cache for web/grounded lists.
    if (
        response_language == "ar"
        and tier.allow_verdict
        and (ingredients_source or "").strip().lower()
        not in {"web_search", "model_knowledge", "estimate", "estimate_low"}
    ):
        cached_scan = _find_cached_scan(session, ingredients_hash, skin_type)
    # Cache no longer requires stored alternatives (PROMPT 26 removed them).
    if cached_scan is not None:
        scan = _save_scan_result(
            session,
            user_id=user_id,
            ingredients_text=resolved_ingredients,
            skin_type=skin_type,
            ingredients_hash=ingredients_hash,
            analysis={
                "safety_score": cached_scan.safety_score,
                "skin_type_compatibility": cached_scan.skin_type_compatibility,
                "harmful_ingredients": cached_scan.harmful_ingredients,
                "medical_verdict": cached_scan.medical_verdict,
                "recommended_alternatives": [],
                "natural_tip": getattr(cached_scan, "natural_tip", "") or "",
                "product_category": getattr(cached_scan, "product_category", None),
            },
            detected_brand=detected_brand
            or (getattr(cached_scan, "product_brand", None) or ""),
            detected_product_name=detected_product_name
            or (getattr(cached_scan, "product_name", None) or ""),
            ingredients_source=ingredients_source,
            analysis_source=analysis_source,
        )
        # Always compute + store full tips (no Gemini). Tier the response shape.
        full_conflicts = _conflicts_for_candidate_vs_history(
            session,
            user_id=user_id,
            candidate_name=detected_product_name
            or _scan_product_label(resolved_ingredients),
            candidate_ingredients=resolved_ingredients,
            language=response_language,
            exclude_scan_id=scan.scan_id,
        )
        _persist_scan_conflicts(session, scan, full_conflicts)
        vip_conflicts, basic_conflicts = _tier_conflict_payload(
            user, full_conflicts, language=response_language
        )
        try:
            run_in_award_session(
                on_scan_success,
                user_id=user_id,
                ref_id=str(scan.scan_id or ""),
            )
        except Exception:
            logger.exception("points on product scan (cache) failed (non-fatal)")
        guidance = _guidance_for_scan(
            skin_type=skin_type,
            concerns=face_concerns,
            harmful_ingredients=scan.harmful_ingredients,
            sensitivity_level=skin_profile.sensitivity_level,
            language=response_language,
        )
        _emit_scan_event(
            "cache_hit",
            layer=_scan_event_layer,
            ingredient_basis=_scan_event_basis,
            product_id=getattr(scan, "scan_id", None),
        )
        return _build_scan_response(
            scan,
            from_cache=True,
            ingredient_conflicts=vip_conflicts,
            ingredient_conflicts_basic=basic_conflicts,
            ingredients_source=ingredients_source,
            ingredients_source_label=ingredients_source_label,
            detected_product_name=detected_product_name,
            detected_brand=detected_brand,
            user_name=first_name(user.full_name),
            guidance=guidance,
            language=response_language,
            analysis_source=analysis_source,
            confidence=confidence,
            lookup_notice=lookup_notice,
            ingredients_partial=ingredients_partial,
            found_ingredients=found_ings,
            verification=verification,
            grounding_host=grounding_host,
            eval_debug=_pack_eval_debug(),
            sensitivity_mode=sensitivity_mode,
            sensitivity_triggers=sensitivity_triggers,
        )

    # PROMPT 50B/50C — no-verdict tiers (partial / unverified): conflicts only.
    if not tier.allow_verdict:
        from ai_service import coerce_product_category
        from lib.services.scan_display import resolve_scan_category

        category = coerce_product_category(
            resolve_scan_category(
                product_category=None,
                brand=detected_brand,
                product_name=detected_product_name,
                ingredients_text=resolved_ingredients,
            )
        )
        analysis = {
            "safety_score": 0,
            "skin_type_compatibility": False,
            "harmful_ingredients": [],
            "medical_verdict": lookup_notice,
            "recommended_alternatives": [],
            "natural_tip": "",
            "product_category": category,
        }
        saved = True
        try:
            scan = _save_scan_result(
                session,
                user_id=user_id,
                ingredients_text=resolved_ingredients,
                skin_type=skin_type,
                ingredients_hash=ingredients_hash,
                analysis=analysis,
                detected_brand=detected_brand,
                detected_product_name=detected_product_name,
                ingredients_source=ingredients_source,
                analysis_source=analysis_source,
            )
        except Exception:
            logger.exception("partial scan save failed — ephemeral")
            saved = False
            scan = _ephemeral_scan_from_analysis(
                user_id=user_id,
                ingredients_text=resolved_ingredients,
                skin_type=skin_type,
                ingredients_hash=ingredients_hash,
                analysis=analysis,
            )
        full_conflicts: list[IngredientConflictWarning] = []
        if saved:
            full_conflicts = _conflicts_for_candidate_vs_history(
                session,
                user_id=user_id,
                candidate_name=detected_product_name
                or _scan_product_label(resolved_ingredients),
                candidate_ingredients=resolved_ingredients,
                language=response_language,
                exclude_scan_id=scan.scan_id,
            )
            try:
                _persist_scan_conflicts(session, scan, full_conflicts)
            except Exception:
                logger.exception("persist partial conflicts failed (non-fatal)")
        vip_conflicts, basic_conflicts = _tier_conflict_payload(
            user, full_conflicts, language=response_language
        )
        if saved:
            try:
                run_in_award_session(
                    on_scan_success,
                    user_id=user_id,
                    ref_id=str(scan.scan_id or ""),
                )
            except Exception:
                logger.exception("points on partial scan failed (non-fatal)")
        guidance = _guidance_for_scan(
            skin_type=skin_type,
            concerns=face_concerns,
            harmful_ingredients=[],
            sensitivity_level=skin_profile.sensitivity_level,
            language=response_language,
            category=category,
        )
        _emit_scan_event(
            "verdict",
            layer=_scan_event_layer,
            ingredient_basis=_scan_event_basis
            if _scan_event_basis != "none"
            else ("partial" if ingredients_partial else "full"),
            product_id=getattr(scan, "scan_id", None),
        )
        return _build_scan_response(
            scan,
            from_cache=False,
            ingredient_conflicts=vip_conflicts,
            ingredient_conflicts_basic=basic_conflicts,
            ingredients_source=ingredients_source,
            ingredients_source_label=ingredients_source_label,
            detected_product_name=detected_product_name,
            detected_brand=detected_brand,
            user_name=first_name(user.full_name),
            guidance=guidance,
            saved=saved,
            language=response_language,
            analysis_source=analysis_source,
            confidence=confidence,
            lookup_notice=lookup_notice,
            ingredients_partial=ingredients_partial,
            found_ingredients=found_ings,
            verification=verification,
            grounding_host=grounding_host,
            eval_debug=_pack_eval_debug(),
            product_category_override=category,
        )

    try:
        _t_analyze = time.perf_counter()
        analysis = await asyncio.wait_for(
            _analyze_ingredients_with_retry(
                resolved_ingredients,
                skin_profile.skin_type,
                response_language,
                skin_profile.age_range or "",
                user_country,
                NAME_PLACEHOLDER,
                sensitivity_level or "low",
                sensitivity_mode,
                sensitivity_triggers,
            ),
            timeout=_scan_remaining(),
        )
        timing_debug["analyze"] = round(time.perf_counter() - _t_analyze, 3)
    except asyncio.TimeoutError:
        logger.warning(
            "scan analyze_ingredients timed out (e2e budget %ss)",
            SCAN_ANALYZE_TIMEOUT_SECONDS,
        )
        _emit_scan_event("error", layer=_scan_event_layer, ingredient_basis="none")
        _raise_scan_error(
            status.HTTP_504_GATEWAY_TIMEOUT,
            "scan_timeout",
            language=response_language,
            skin_type=skin_type,
            concerns=face_concerns,
            sensitivity_level=sensitivity_level,
        )
    except Exception as exc:
        logger.exception("scan analyze_ingredients (%s)", type(exc).__name__)
        _emit_scan_event("error", layer=_scan_event_layer, ingredient_basis="none")
        _raise_scan_error(
            status.HTTP_502_BAD_GATEWAY,
            "server_error_retry",
            language=response_language,
            skin_type=skin_type,
            concerns=face_concerns,
            sensitivity_level=sensitivity_level,
        )

    analysis["recommended_alternatives"] = []

    saved = True
    try:
        scan = _save_scan_result(
            session,
            user_id=user_id,
            ingredients_text=resolved_ingredients,
            skin_type=skin_type,
            ingredients_hash=ingredients_hash,
            analysis=analysis,
            detected_brand=detected_brand,
            detected_product_name=detected_product_name,
            ingredients_source=ingredients_source,
            analysis_source=analysis_source,
        )
    except Exception:
        logger.exception("scan history save failed — returning unsaved analysis")
        saved = False
        scan = _ephemeral_scan_from_analysis(
            user_id=user_id,
            ingredients_text=resolved_ingredients,
            skin_type=skin_type,
            ingredients_hash=ingredients_hash,
            analysis=analysis,
        )

    full_conflicts: list[IngredientConflictWarning] = []
    if saved:
        full_conflicts = _conflicts_for_candidate_vs_history(
            session,
            user_id=user_id,
            candidate_name=detected_product_name
            or _scan_product_label(resolved_ingredients),
            candidate_ingredients=resolved_ingredients,
            language=response_language,
            exclude_scan_id=scan.scan_id,
        )
        try:
            _persist_scan_conflicts(session, scan, full_conflicts)
        except Exception:
            logger.exception("persist scan conflicts failed (non-fatal)")
    vip_conflicts, basic_conflicts = _tier_conflict_payload(
        user, full_conflicts, language=response_language
    )
    if saved:
        try:
            run_in_award_session(
                on_scan_success,
                user_id=user_id,
                ref_id=str(scan.scan_id or ""),
            )
        except Exception:
            logger.exception("points on product scan failed (non-fatal)")
    guidance = _guidance_for_scan(
        skin_type=skin_type,
        concerns=face_concerns,
        harmful_ingredients=scan.harmful_ingredients,
        sensitivity_level=sensitivity_level,
        sensitivity_mode=sensitivity_mode,
        sensitivity_triggers=sensitivity_triggers,
        language=response_language,
        category=str(analysis.get("product_category") or "general"),
    )
    trigger_matches = [
        PersonalTriggerMatch(
            code=str(m.get("code") or ""),
            ingredient=str(m.get("ingredient") or ""),
        )
        for m in (analysis.get("personal_trigger_matches") or [])
        if isinstance(m, dict) and str(m.get("ingredient") or "").strip()
    ]
    _emit_scan_event(
        "verdict",
        layer=_scan_event_layer,
        ingredient_basis=_scan_event_basis
        if _scan_event_basis != "none"
        else "full",
        product_id=getattr(scan, "scan_id", None),
    )
    return _build_scan_response(
        scan,
        from_cache=False,
        ingredient_conflicts=vip_conflicts,
        ingredient_conflicts_basic=basic_conflicts,
        ingredients_source=ingredients_source,
        ingredients_source_label=ingredients_source_label,
        detected_product_name=detected_product_name,
        detected_brand=detected_brand,
        user_name=first_name(user.full_name),
        guidance=guidance,
        saved=saved,
        language=response_language,
        analysis_source=analysis_source,
        confidence=confidence,
        lookup_notice=lookup_notice,
        ingredients_partial=False,
        found_ingredients=found_ings,
        verification=verification,
        grounding_host=grounding_host,
        eval_debug=_pack_eval_debug(),
        personal_trigger_matches=trigger_matches,
        personal_note=(str(analysis.get("personal_note") or "").strip() or None),
        sensitivity_mode=sensitivity_mode,
        sensitivity_triggers=sensitivity_triggers,
    )


def _scan_product_label(ingredients_text: str) -> str:
    text = (ingredients_text or "").strip()
    if not text:
        return "Product"
    for line in text.splitlines():
        if line.upper().startswith("PRODUCT:"):
            label = line.split(":", 1)[1].strip()
            if label:
                return label[:52] if len(label) <= 52 else f"{label[:49]}..."
    first_line = text.split("\n", maxsplit=1)[0]
    label = first_line.split(",", maxsplit=1)[0].strip()
    if len(label) > 52:
        return f"{label[:49]}..."
    return label or "Product"


def _history_item_from_scan(
    scan: ScanHistory,
    user_name: str = "",
    *,
    user: User | None = None,
    language: str = "ar",
    concerns: list[str] | None = None,
    sensitivity_level: str | None = None,
    sensitivity_mode: str | None = None,
    sensitivity_triggers: list[str] | None = None,
) -> "ScanHistoryItemResponse":
    from lib.services.personal_note import personal_note_for_scan
    from lib.services.skin_type_labels import (
        neutralize_flag_text,
        neutralize_skin_type_labels,
    )

    stored_full: list[IngredientConflictWarning] = []
    for item in getattr(scan, "ingredient_conflicts", None) or []:
        if isinstance(item, dict):
            try:
                stored_full.append(IngredientConflictWarning.model_validate(item))
            except Exception:
                continue
    vip_conflicts, basic_conflicts = _tier_conflict_payload(
        user, stored_full, language=language
    )
    # Guidance computed on read — never persisted; legacy alts stripped.
    guidance = _guidance_for_scan(
        skin_type=scan.skin_type,
        concerns=concerns,
        harmful_ingredients=scan.harmful_ingredients,
        sensitivity_level=sensitivity_level,
        language=language,
    )
    from lib.services.scan_display import scan_identity_fields

    identity = scan_identity_fields(scan, language=language)
    return ScanHistoryItemResponse(
        scan_id=scan.scan_id or 0,
        product_label=identity["product_label"],
        ingredients_text=scan.ingredients_text,
        skin_type=scan.skin_type,
        compatibility_score=scan.compatibility_score,
        safety_score=scan.safety_score,
        skin_type_compatibility=scan.skin_type_compatibility,
        harmful_ingredients=[
            neutralize_flag_text(f, language) for f in (scan.harmful_ingredients or [])
        ],
        medical_verdict=neutralize_skin_type_labels(
            _personalize_scan_text(scan.medical_verdict, user_name), language
        ),
        recommended_alternatives=[],
        alternatives=[],
        guidance=guidance,
        natural_tip=neutralize_skin_type_labels(
            _personalize_scan_text(getattr(scan, "natural_tip", "") or "", user_name),
            language,
        ),
        ingredient_conflicts=vip_conflicts,
        ingredient_conflicts_basic=basic_conflicts,
        scan_date=scan.scan_date,
        brand=identity["brand"],
        product_name=identity["product_name"],
        display_name=identity["display_name"],
        category=identity["category"],
        # PROMPT 55B — computed from stored scan facts (no DB column).
        personal_note=personal_note_for_scan(
            scan,
            lang=language,
            mode=sensitivity_mode or "none",
            triggers=sensitivity_triggers,
        ),
    )


def _profile_sensitivity_kwargs(skin_profile: SkinProfile | None) -> dict[str, Any]:
    """Sensitivity mode/triggers for read-time personal notes (additive)."""
    if skin_profile is None:
        return {"sensitivity_mode": "none", "sensitivity_triggers": []}
    from lib.services.sensitivity_profile import read_profile_sensitivity

    mode, triggers, _level = read_profile_sensitivity(skin_profile)
    return {"sensitivity_mode": mode, "sensitivity_triggers": list(triggers)}


class ScanHistoryItemResponse(BaseModel):
    scan_id: int
    product_label: str
    ingredients_text: str
    skin_type: str
    compatibility_score: float
    safety_score: int
    skin_type_compatibility: bool
    harmful_ingredients: list[HarmfulIngredient]
    medical_verdict: str
    recommended_alternatives: list[RecommendedAlternative] = []
    alternatives: list[RecommendedAlternative] = []
    guidance: ScanGuidance | None = None
    natural_tip: str = ""
    ingredient_conflicts: list[IngredientConflictWarning] = []
    ingredient_conflicts_basic: list[IngredientConflictBasicWarning] = []
    scan_date: datetime
    # PROMPT 41B — additive fields for Brand+Name titles.
    brand: str = ""
    product_name: str = ""
    display_name: str = ""
    category: str = "unknown"
    # PROMPT 55B — additive; "" for no-verdict scans.
    personal_note: str = ""


class MissingProductRequest(BaseModel):
    product_name: str = ""
    brand: str = ""
    reason: str = "back_label_unreadable"
    failed_attempts: int = 2


class MissingProductResponse(BaseModel):
    recorded: bool = True
    missing_product_id: int = 0


@app.post(
    "/scan/missing-products",
    response_model=MissingProductResponse,
    status_code=status.HTTP_201_CREATED,
)
def record_missing_product(
    payload: MissingProductRequest,
    user_id: int = Depends(get_current_user_id),
    session: Session = Depends(get_session),
):
    """SCAN-1 — record a product after two failed back-label photo attempts."""
    row = MissingProduct(
        user_id=user_id,
        product_name=(payload.product_name or "").strip()[:200],
        brand=(payload.brand or "").strip()[:200],
        reason=(payload.reason or "back_label_unreadable").strip()[:80],
        failed_attempts=max(2, int(payload.failed_attempts or 2)),
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return MissingProductResponse(
        recorded=True,
        missing_product_id=int(row.missing_product_id or 0),
    )


@app.get("/scan/history", response_model=list[ScanHistoryItemResponse])
def get_scan_history(
    user_id: int = Depends(get_current_user_id),
    session: Session = Depends(get_session),
    limit: int = Query(default=50, ge=1, le=100, description="Max rows (newest first)"),
    days: int | None = Query(
        default=None,
        ge=1,
        le=365,
        description="Optional: only scans from the last N days",
    ),
):
    user = session.get(User, user_id)
    user_name = first_name(getattr(user, "full_name", None))
    query = (
        select(ScanHistory)
        .where(ScanHistory.user_id == user_id)
        .order_by(ScanHistory.scan_date.desc())
    )
    if days is not None:
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        # Naive DB timestamps: compare against UTC-wall equivalent.
        cutoff_naive = cutoff.replace(tzinfo=None)
        query = query.where(ScanHistory.scan_date >= cutoff_naive)
    scans = session.exec(query.limit(limit)).all()
    face_concerns = _latest_face_concerns(session, user_id)
    skin_profile = session.exec(
        select(SkinProfile).where(SkinProfile.user_id == user_id)
    ).first()
    sensitivity = getattr(skin_profile, "sensitivity_level", None) if skin_profile else None
    lang = resolve_request_language(None, user) if user else "ar"

    return [
        _history_item_from_scan(
            scan,
            user_name,
            user=user,
            language=lang,
            concerns=face_concerns,
            sensitivity_level=sensitivity,
            **_profile_sensitivity_kwargs(skin_profile),
        )
        for scan in scans
    ]


@app.get("/scan/history/{scan_id}", response_model=ScanHistoryItemResponse)
def get_scan_history_item(
    scan_id: int,
    user_id: int = Depends(get_current_user_id),
    session: Session = Depends(get_session),
):
    scan = session.get(ScanHistory, scan_id)
    if scan is None or scan.user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Scan not found.",
        )
    user = session.get(User, user_id)
    user_name = first_name(getattr(user, "full_name", None))
    face_concerns = _latest_face_concerns(session, user_id)
    skin_profile = session.exec(
        select(SkinProfile).where(SkinProfile.user_id == user_id)
    ).first()
    sensitivity = getattr(skin_profile, "sensitivity_level", None) if skin_profile else None
    lang = resolve_request_language(None, user) if user else "ar"
    return _history_item_from_scan(
        scan,
        user_name,
        user=user,
        language=lang,
        concerns=face_concerns,
        sensitivity_level=sensitivity,
        **_profile_sensitivity_kwargs(skin_profile),
    )


class ScanHistoryPatchRequest(BaseModel):
    """PROMPT 41B rename + PROMPT 42A category assign (additive)."""

    display_name: str | None = Field(default=None, max_length=80)
    product_category: str | None = None


# Backward-compatible alias for older imports / docs.
ScanHistoryRenameRequest = ScanHistoryPatchRequest


@app.patch("/scan/history/{scan_id}", response_model=ScanHistoryItemResponse)
def patch_scan_history_item(
    scan_id: int,
    body: ScanHistoryPatchRequest,
    user_id: int = Depends(get_current_user_id),
    session: Session = Depends(get_session),
):
    """Rename and/or set product_category; ownership-checked."""
    scan = session.get(ScanHistory, scan_id)
    if scan is None or scan.user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Scan not found.",
        )
    name = (body.display_name or "").strip() if body.display_name is not None else ""
    cat_raw = body.product_category
    if not name and cat_raw is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="display_name or product_category is required.",
        )
    if name:
        scan.custom_display_name = name[:80]
    if cat_raw is not None:
        canon = coerce_product_category(str(cat_raw))
        if canon == "unknown" and str(cat_raw).strip().lower() not in {
            "unknown",
            "",
        }:
            # Allow explicit unknown; reject junk.
            if not str(cat_raw).strip():
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="Invalid product_category.",
                )
            # Map empty → unknown; unrecognized → 422
            from lib.services.routine_taxonomy import (
                CANONICAL_CATEGORIES,
                LEGACY_TO_CANONICAL,
                _norm,
            )

            n = _norm(cat_raw)
            if n not in CANONICAL_CATEGORIES and n not in LEGACY_TO_CANONICAL and n != "unknown":
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="Invalid product_category.",
                )
        scan.product_category = canon
    session.add(scan)
    session.commit()
    session.refresh(scan)
    user = session.get(User, user_id)
    user_name = first_name(getattr(user, "full_name", None))
    face_concerns = _latest_face_concerns(session, user_id)
    skin_profile = session.exec(
        select(SkinProfile).where(SkinProfile.user_id == user_id)
    ).first()
    sensitivity = getattr(skin_profile, "sensitivity_level", None) if skin_profile else None
    lang = resolve_request_language(None, user) if user else "ar"
    return _history_item_from_scan(
        scan,
        user_name,
        user=user,
        language=lang,
        concerns=face_concerns,
        sensitivity_level=sensitivity,
        **_profile_sensitivity_kwargs(skin_profile),
    )


def _routine_candidates_response(
    *,
    user_id: int,
    session: Session,
    language: str | None,
    include_all_scans: bool = False,
):
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="User not found.")
    enforce_feature_access(
        session,
        user,
        "routine_from_products",
        consume=False,
        ignore_quota=True,
    )
    lang = resolve_request_language(language, user)
    return build_routine_candidates(
        session,
        user_id=user_id,
        language=lang,
        include_all_scans=include_all_scans,
    )


@app.get("/api/v1/routine/candidates")
def get_routine_candidates(
    language: str | None = None,
    include_all_scans: bool = False,
    user_id: int = Depends(get_current_user_id),
    session: Session = Depends(get_session),
):
    """PROMPT 42A / 55D — candidates; ``include_all_scans`` opts into 55B listing."""
    return _routine_candidates_response(
        user_id=user_id,
        session=session,
        language=language,
        include_all_scans=include_all_scans,
    )


@app.get("/routine/from-products/candidates")
def get_routine_candidates_alias(
    language: str | None = None,
    include_all_scans: bool = False,
    user_id: int = Depends(get_current_user_id),
    session: Session = Depends(get_session),
):
    """Alias for mobile 42B clients that call /routine/from-products/candidates."""
    return _routine_candidates_response(
        user_id=user_id,
        session=session,
        language=language,
        include_all_scans=include_all_scans,
    )


@app.get("/api/v1/routine/goals")
def get_routine_goals(
    user_id: int = Depends(get_current_user_id),
    session: Session = Depends(get_session),
):
    """PROMPT 42A — goal codes from a fresh face scan, else general goals."""
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="User not found.")
    enforce_feature_access(
        session,
        user,
        "routine_from_products",
        consume=False,
        ignore_quota=True,
    )
    return build_routine_goals(session, user_id=user_id)


class TodayInsightResponse(BaseModel):
    skin_type: str
    current_phase: str
    tip: str
    local_date: str | None = None


def resolve_tip_local_date(
    *,
    local_date: str | None,
    tz_offset_minutes: int | None,
    now_utc: datetime | None = None,
) -> str:
    """PROMPT 41A — prefer client YYYY-MM-DD; else derive from tz offset."""
    raw = (local_date or "").strip()
    if raw:
        try:
            date.fromisoformat(raw)
            return raw
        except ValueError:
            pass
    from lib.services.points_service import (
        DEFAULT_UTC_OFFSET_MINUTES,
        local_date_for,
    )

    now = now_utc or datetime.now(timezone.utc)
    offset = (
        DEFAULT_UTC_OFFSET_MINUTES
        if tz_offset_minutes is None
        else int(tz_offset_minutes)
    )
    return local_date_for(now, offset).isoformat()


@app.get("/insights/today", response_model=TodayInsightResponse)
def get_today_insight(
    user_id: int = Depends(get_current_user_id),
    session: Session = Depends(get_session),
    language: str | None = Query(
        default=None, description="لغة تطبيق المستخدمة الحالية (ar|en)"
    ),
    temperature: Optional[float] = Query(default=None, description="درجة الحرارة بالمئوية"),
    humidity: Optional[float] = Query(default=None, description="نسبة الرطوبة"),
    uv_index: Optional[float] = Query(default=None, description="مؤشر الأشعة فوق البنفسجية"),
    weather_condition: Optional[str] = Query(
        default=None,
        description="وصف حالة الجو (مثل Sunny/Humid/Hot)",
    ),
    local_date: Optional[str] = Query(
        default=None,
        description="User local calendar date YYYY-MM-DD (PROMPT 41A)",
    ),
    tz_offset_minutes: Optional[int] = Query(
        default=None,
        description="Minutes east of UTC for the device/local tip day",
    ),
):
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="User not found.")
    enforce_feature_access(session, user, "daily_tip", consume=True)

    skin_profile = _require_skin_profile(session, user_id)

    latest_cycle = session.exec(
        select(MenstrualCycle)
        .where(MenstrualCycle.user_id == user_id)
        .order_by(MenstrualCycle.cycle_start_date.desc())
    ).first()

    current_phase = latest_cycle.current_phase if latest_cycle else "normal"
    response_language = resolve_request_language(language, user)
    condition = (weather_condition or "").strip() or None
    tip_day = resolve_tip_local_date(
        local_date=local_date,
        tz_offset_minutes=tz_offset_minutes,
    )

    try:
        tip = generate_daily_tip(
            skin_profile.skin_type,
            current_phase,
            language=response_language,
            country_code=getattr(user, "country", None) or "EG",
            temperature=temperature,
            humidity=humidity,
            uv_index=uv_index,
            weather_condition=condition,
            user_name=first_name(user.full_name),
            user_id=user_id,
            local_date=tip_day,
            tz_offset_minutes=tz_offset_minutes,
        )
    except Exception as exc:
        raise _http_502(exc, context="insights generate_daily_tip") from exc

    return TodayInsightResponse(
        skin_type=skin_profile.skin_type,
        current_phase=current_phase,
        tip=tip,
        local_date=tip_day,
    )


class RoutineGenerateRequest(BaseModel):
    skin_concern: str
    language: str | None = None
    # When True, regenerate without burning (or rejecting on) the daily
    # quota — used by the mobile app after an Arabic↔English language
    # switch so free users aren't blocked mid-UX by FEATURE_LIMIT_REACHED.
    for_language_change: bool = False


class RoutineCategoryProduct(BaseModel):
    id: int
    name: str
    when: list[str] = []


class RoutineCategoryGroup(BaseModel):
    key: str
    products: list[RoutineCategoryProduct] = []


class RoutineMissingCategory(BaseModel):
    key: str
    required: bool = True
    reason_short: str = ""
    guidance: dict[str, Any] = Field(default_factory=dict)
    uncertain: bool = False
    # PROMPT 30B additive (old APKs ignore).
    reason_code: str = "none_owned"
    left_out_ids: list[int] = []


class RoutineGenerateResponse(BaseModel):
    skin_type: str
    skin_concern: str
    morning_steps: list[str]
    night_steps: list[str]
    expert_advice: str
    missing_essential_steps: list[str] = []
    ingredient_conflicts: list[IngredientConflictWarning] = []
    ingredient_conflicts_basic: list[IngredientConflictBasicWarning] = []
    cycle_phase: str = "normal"
    cycle_adjusted: bool = False
    # PROMPT 27A / 42A: categories use the official 8 canonical keys.
    categories: list[RoutineCategoryGroup] = []
    excluded_count: int = 0
    excluded_ids: list[int] = []
    unscanned_count: int = 0
    missing: list[RoutineMissingCategory] = []
    chat_prefill_key: str = ""
    # PROMPT 30B additive.
    unscanned_names: list[str] = []
    # PROMPT 42A — legacy short keys for old clients (additive).
    legacy_categories: list[RoutineCategoryGroup] = []
    goal_notes: list[dict[str, str]] = []
    personalized_from: list[str] = []


def _user_cycle_phase(session: Session, user_id: int) -> str:
    cycle = _get_latest_cycle(session, user_id)
    if cycle is None:
        return "normal"
    return _normalize_cycle_phase(cycle.current_phase)


def _routine_cycle_adjusted(phase: str) -> bool:
    """True only when the routine is actually frequency-tuned for the phase."""
    return phase in {"menstrual", "follicular", "luteal"}


class RoutineFromProductsRequest(BaseModel):
    products: list[str] = []
    # Legacy alias used by some older clients / scripts (PROMPT 39).
    product_names: list[str] = []
    # PROMPT 42A — preferred: selected scan-history ids (not free text).
    product_ids: list[int] = []
    scan_ids: list[int] = []  # alias
    goals: list[str] = []
    language: str | None = None
    for_language_change: bool = False
    # Optional declared allergies / personal suspects (additive; old APKs omit).
    allergies: list[str] = []
    # PROMPT 55D — False (default) = pre-55B; True = 55B red-eligible.
    include_all_scans: bool = False

    def resolved_product_ids(self) -> list[int]:
        ids: list[int] = []
        for raw in list(self.product_ids or []) + list(self.scan_ids or []):
            try:
                value = int(raw)
            except (TypeError, ValueError):
                continue
            if value > 0 and value not in ids:
                ids.append(value)
        return ids

    def resolved_products(self) -> list[str]:
        primary = [p.strip() for p in (self.products or []) if p and str(p).strip()]
        if primary:
            return primary
        return [
            p.strip()
            for p in (self.product_names or [])
            if p and str(p).strip()
        ]


@app.post("/routine/from-products", response_model=RoutineGenerateResponse)
def generate_routine_from_products(
    payload: RoutineFromProductsRequest,
    user_id: int = Depends(get_current_user_id),
    session: Session = Depends(get_session),
):
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="User not found.")
    # Paid-only feature (separate from the free profile-based routine).
    # Language-switch regenerations still require a paid tier, but don't
    # burn the daily quota once the user is already allowed in.
    enforce_feature_access(
        session,
        user,
        "routine_from_products",
        consume=not payload.for_language_change,
        ignore_quota=payload.for_language_change,
    )

    skin_profile = _require_skin_profile(session, user_id)
    selected_ids = payload.resolved_product_ids()
    cleaned = payload.resolved_products()
    if not selected_ids and not cleaned:
        raise api_error(status.HTTP_400_BAD_REQUEST, "routine_needs_product")

    cycle_phase = _user_cycle_phase(session, user_id)
    response_language = resolve_request_language(payload.language, user)
    selected_goals = normalize_selected_goals(list(payload.goals or []))

    history = session.exec(
        select(ScanHistory)
        .where(ScanHistory.user_id == user_id)
        .order_by(ScanHistory.scan_date.desc())
    ).all()
    history_list = list(history)
    scans_by_id = {
        int(s.scan_id): s for s in history_list if getattr(s, "scan_id", None)
    }

    def _match(name: str) -> ScanHistory | None:
        return _match_scan_by_product_name(history_list, name)

    def _stored_category(name: str, scan: ScanHistory | None) -> str | None:
        # Order: ScanHistory.product_category → Product.category → None (keyword map).
        _ = name
        if scan is None:
            return None
        from ai_service import coerce_product_category

        scan_cat = getattr(scan, "product_category", None)
        if scan_cat is not None and str(scan_cat).strip():
            coerced = coerce_product_category(str(scan_cat))
            if coerced != "unknown":
                return coerced
        product_id = getattr(scan, "product_id", None)
        if not product_id:
            return None
        product = session.get(Product, product_id)
        if product is None:
            return None
        return (product.category or "").strip() or None

    if selected_ids:
        # Ownership: only the caller's own scan ids are considered.
        partitioned = partition_owned_products_by_ids(
            selected_ids,
            scans_by_id=scans_by_id,
            allergies=list(payload.allergies or []),
            language=response_language,
            include_all_scans=bool(payload.include_all_scans),
        )
    else:
        partitioned = partition_owned_products(
            cleaned,
            match_scan=_match,
            allergies=list(payload.allergies or []),
            stored_category_for=_stored_category,
            include_all_scans=bool(payload.include_all_scans),
        )
    eligible_names: list[str] = list(partitioned["eligible_names"])

    face_row = latest_face_scan(session, user_id)
    used_face = face_scan_is_fresh(face_row)
    face_summary = ""
    if used_face and face_row is not None:
        face_summary = (getattr(face_row, "summary", "") or "").strip()

    if eligible_names:
        product_slots = {
            str(e["name"]): list(e.get("when") or [])
            for e in partitioned["eligible"]
        }
        # PROMPT 55B/55D — when include_all_scans, red products are allowed;
        # tell the model which ones carry a scan concern for the caution line.
        # When the flag is false, reds are not eligible so context is all-passed.
        product_scan_context = [
            {
                "name": str(e["name"]),
                "passed": bool(e.get("passed", True)),
                "verdict": "passed" if e.get("passed", True) else "red",
                "safety_score": int(e.get("safety_score") or 0),
                "flags": list(e.get("flags") or []),
            }
            for e in partitioned["eligible"]
        ]
        gen_kwargs: dict = {
            "country_code": getattr(user, "country", None) or "EG",
            "user_name": first_name(user.full_name),
            "current_phase": cycle_phase,
            "product_slots": product_slots,
        }
        if payload.include_all_scans:
            gen_kwargs["product_scan_context"] = product_scan_context
        try:
            routine = generate_routine_from_owned_products(
                skin_profile.skin_type,
                eligible_names,
                response_language,
                **gen_kwargs,
            )
        except Exception as exc:
            raise _http_502(exc, context="routine from_products") from exc
    else:
        # Empty eligible set — no Gemini call; legacy fields stay valid lists.
        if response_language == "en":
            routine = {
                "morning_steps": [],
                "night_steps": [],
                "expert_advice": (
                    "None of the products you listed currently qualify for a "
                    "routine based on their scan results. Scan products that "
                    "passed your check, then try again."
                ),
                "missing_essential_steps": [
                    "cleanser",
                    "moisturizer",
                    "sunscreen",
                ],
            }
        else:
            routine = {
                "morning_steps": [],
                "night_steps": [],
                "expert_advice": (
                    "مفيش منتجات مناسبة حاليًا للروتين بناءً على نتائج الفحص. "
                    "افحصي منتجات عدّت فحصكِ وجرّبي تاني."
                ),
                "missing_essential_steps": [
                    "غسول",
                    "مرطب",
                    "واقي شمس",
                ],
            }

    # Soft personalization note (additive; does not invent products).
    # Stored face-scan summaries keep the language of the day she scanned;
    # only splice one written in the response language.
    if (
        face_summary
        and isinstance(routine, dict)
        and text_matches_language(face_summary, language=response_language)
    ):
        advice = str(routine.get("expert_advice") or "")
        if face_summary[:120] not in advice:
            marker = (
                f" Face-scan note considered: {face_summary[:160]}"
                if response_language == "en"
                else f" ملاحظة من مسح الوجه: {face_summary[:160]}"
            )
            routine["expert_advice"] = (advice + marker).strip()
    goal_labels = goal_labels_for(selected_goals, language=response_language)
    if goal_labels and isinstance(routine, dict):
        goals_line = (
            ", ".join(goal_labels) if response_language == "en" else "، ".join(goal_labels)
        )
        advice = str(routine.get("expert_advice") or "")
        if goals_line not in advice:
            marker = (
                f" Goals in focus: {goals_line}."
                if response_language == "en"
                else f" الأهداف اللي في التركيز: {goals_line}."
            )
            routine["expert_advice"] = (advice + " " + marker).strip()

    products_payload: list[dict[str, Any]] = []
    routine_slots: dict[str, str] = {}
    morning_steps = list(routine.get("morning_steps") or [])
    night_steps = list(routine.get("night_steps") or [])
    # Conflicts ONLY on the eligible set (PROMPT 27A).
    for name in eligible_names:
        match = _match(name)
        products_payload.append(
            {
                "name": name,
                "ingredients_text": match.ingredients_text if match else name,
            }
        )
        # Prefer deterministic when from category grouping when available.
        eligible_row = next(
            (e for e in partitioned["eligible"] if e["name"] == name),
            None,
        )
        if eligible_row and eligible_row.get("when"):
            whens = eligible_row["when"]
            if whens == ["am"]:
                routine_slots[name] = "am"
            elif whens == ["pm"]:
                routine_slots[name] = "pm"
            elif set(whens) >= {"am", "pm"}:
                routine_slots[name] = "both"
            else:
                routine_slots[name] = _infer_routine_slot(
                    name, morning_steps, night_steps
                )
        else:
            routine_slots[name] = _infer_routine_slot(
                name, morning_steps, night_steps
            )
    raw = (
        conflict_checker_service.check_products(
            products_payload,
            language=response_language,
            routine_slots=routine_slots or None,
        )
        if products_payload
        else []
    )
    full_conflicts = [
        IngredientConflictWarning.model_validate(item) for item in raw
    ]
    vip_conflicts, basic_conflicts = _tier_conflict_payload(
        user, full_conflicts, language=response_language
    )
    # Persist ONLY the eligible set (+ goals/summary for chat grounding).
    result_summary = str(routine.get("expert_advice") or "")[:200]
    upsert_latest_routine(
        session,
        user_id=user_id,
        kind=KIND_OWNED_PRODUCTS,
        morning_steps=morning_steps,
        night_steps=night_steps,
        product_names=eligible_names,
        goals=selected_goals,
        result_summary=result_summary,
        commit=True,
    )

    face_concerns = _latest_face_concerns(session, user_id)
    missing_raw = build_missing_entries(
        set(partitioned["present_categories"]),
        unknown_count=int(partitioned["unknown_count"]),
        language=response_language,
        skin_type=skin_profile.skin_type,
        concerns=face_concerns,
        excluded_products=list(partitioned.get("excluded_products") or []),
    )

    return RoutineGenerateResponse(
        skin_type=skin_profile.skin_type,
        skin_concern="owned_products",
        morning_steps=routine["morning_steps"],
        night_steps=routine["night_steps"],
        expert_advice=routine["expert_advice"],
        missing_essential_steps=routine.get("missing_essential_steps") or [],
        ingredient_conflicts=vip_conflicts,
        ingredient_conflicts_basic=basic_conflicts,
        cycle_phase=cycle_phase,
        cycle_adjusted=_routine_cycle_adjusted(cycle_phase),
        categories=[
            RoutineCategoryGroup(
                key=c["key"],
                products=[
                    RoutineCategoryProduct(
                        id=int(p["id"]),
                        name=str(p["name"]),
                        when=list(p.get("when") or []),
                    )
                    for p in c.get("products") or []
                ],
            )
            for c in partitioned["categories"]
        ],
        legacy_categories=[
            RoutineCategoryGroup(
                key=to_legacy_category(c["key"]),
                products=[
                    RoutineCategoryProduct(
                        id=int(p["id"]),
                        name=str(p["name"]),
                        when=list(p.get("when") or []),
                    )
                    for p in c.get("products") or []
                ],
            )
            for c in partitioned["categories"]
        ],
        excluded_count=int(partitioned["excluded_count"]),
        excluded_ids=[int(i) for i in partitioned["excluded_ids"]],
        unscanned_count=int(partitioned["unscanned_count"]),
        unscanned_names=list(partitioned.get("unscanned_names") or []),
        missing=[RoutineMissingCategory.model_validate(m) for m in missing_raw],
        chat_prefill_key=CHAT_PREFILL_KEY,
        goal_notes=goal_notes_for(selected_goals, language=response_language),
        personalized_from=personalized_from_sources(
            used_scan_history=bool(eligible_names) or bool(selected_ids) or bool(cleaned),
            used_face_scan=bool(used_face and face_summary),
            used_skin_type=bool((skin_profile.skin_type or "").strip()),
            used_cycle=_routine_cycle_adjusted(cycle_phase),
        ),
    )


@app.post("/routine/generate", response_model=RoutineGenerateResponse)
def generate_routine(
    payload: RoutineGenerateRequest,
    user_id: int = Depends(get_current_user_id),
    session: Session = Depends(get_session),
):
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="User not found.")
    # Language-switch regenerations must never blank the home screen with
    # FEATURE_LIMIT_REACHED — they skip the daily quota entirely.
    enforce_feature_access(
        session,
        user,
        "routine_generate",
        consume=not payload.for_language_change,
        ignore_quota=payload.for_language_change,
    )

    skin_profile = _require_skin_profile(session, user_id)
    cycle_phase = _user_cycle_phase(session, user_id)
    response_language = resolve_request_language(payload.language, user)

    try:
        routine = generate_skin_routine(
            skin_profile.skin_type,
            payload.skin_concern,
            response_language,
            country_code=getattr(user, "country", None) or "EG",
            user_name=first_name(user.full_name),
            current_phase=cycle_phase,
        )
    except Exception as exc:
        raise _http_502(exc, context="routine generate") from exc

    upsert_latest_routine(
        session,
        user_id=user_id,
        kind=KIND_GENERAL,
        morning_steps=routine["morning_steps"],
        night_steps=routine["night_steps"],
        product_names=[],
        commit=True,
    )

    return RoutineGenerateResponse(
        skin_type=skin_profile.skin_type,
        skin_concern=payload.skin_concern,
        morning_steps=routine["morning_steps"],
        night_steps=routine["night_steps"],
        expert_advice=routine["expert_advice"],
        missing_essential_steps=[],
        cycle_phase=cycle_phase,
        cycle_adjusted=_routine_cycle_adjusted(cycle_phase),
    )


class PointsSummary(BaseModel):
    awarded: bool = False
    points: int = 0
    reason: str | None = None
    spendable_balance: int = 0
    lifetime_points: int = 0
    level: int = 0
    streak_current: int = 0


class RoutineDailyCompletionResponse(BaseModel):
    date: str
    morning_completed: bool = False
    evening_completed: bool = False
    points: PointsSummary | None = None


class RoutineDailyCompletionUpdate(BaseModel):
    slot: str  # morning | evening
    completed: bool
    date: str | None = None  # YYYY-MM-DD; defaults to today
    utc_offset_minutes: int | None = None


@app.get("/routine/daily-completion", response_model=RoutineDailyCompletionResponse)
def get_routine_daily_completion(
    date_str: str | None = Query(default=None, alias="date"),
    user_id: int = Depends(get_current_user_id),
    session: Session = Depends(get_session),
):
    """Return today's (or given day's) morning/evening completion flags."""
    day = _parse_routine_day(date_str)
    row = session.exec(
        select(RoutineDailyCompletion).where(
            RoutineDailyCompletion.user_id == user_id,
            RoutineDailyCompletion.completion_date == day,
        )
    ).first()
    return RoutineDailyCompletionResponse(
        date=day.isoformat(),
        morning_completed=bool(row and row.morning_completed),
        evening_completed=bool(row and row.evening_completed),
    )


@app.post("/routine/daily-completion", response_model=RoutineDailyCompletionResponse)
def upsert_routine_daily_completion(
    payload: RoutineDailyCompletionUpdate,
    user_id: int = Depends(get_current_user_id),
    session: Session = Depends(get_session),
):
    """Upsert morning/evening completed boolean; award points on False→True."""
    slot = (payload.slot or "").strip().lower()
    if slot not in {"morning", "evening"}:
        raise api_error(status.HTTP_400_BAD_REQUEST, "routine_slot_invalid")
    day = _parse_routine_day(payload.date)
    row = session.exec(
        select(RoutineDailyCompletion).where(
            RoutineDailyCompletion.user_id == user_id,
            RoutineDailyCompletion.completion_date == day,
        )
    ).first()
    if row is None:
        row = RoutineDailyCompletion(
            user_id=user_id,
            completion_date=day,
            morning_completed=False,
            evening_completed=False,
        )
        session.add(row)

    was_morning = bool(row.morning_completed)
    was_evening = bool(row.evening_completed)

    if slot == "morning":
        row.morning_completed = bool(payload.completed)
    else:
        row.evening_completed = bool(payload.completed)
    row.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    session.add(row)
    session.commit()
    session.refresh(row)

    points_summary: PointsSummary | None = None
    if payload.completed:
        try:
            # Main row is already committed above. Awards use a separate
            # session so a Postgres IntegrityError cannot abort this request
            # transaction (SQLite is more forgiving; Postgres aborts the txn).
            batch = run_in_award_session(
                on_routine_slot_completed,
                user_id=user_id,
                day=day,
                slot=slot,
                morning_now=bool(row.morning_completed),
                evening_now=bool(row.evening_completed),
                was_morning=was_morning,
                was_evening=was_evening,
                utc_offset_minutes=payload.utc_offset_minutes,
            )
            points_summary = PointsSummary(
                awarded=batch.awarded,
                points=batch.points,
                reason=batch.reason,
                spendable_balance=batch.spendable_balance,
                lifetime_points=batch.lifetime_points,
                level=batch.level,
                streak_current=batch.streak_current,
            )
        except Exception:
            logger.exception("points on routine completion failed (non-fatal)")

    return RoutineDailyCompletionResponse(
        date=day.isoformat(),
        morning_completed=bool(row.morning_completed),
        evening_completed=bool(row.evening_completed),
        points=points_summary,
    )


def _parse_routine_day(raw: str | None) -> date:
    if not raw or not str(raw).strip():
        return date.today()
    try:
        return date.fromisoformat(str(raw).strip()[:10])
    except ValueError as exc:
        raise api_error(status.HTTP_400_BAD_REQUEST, "routine_date_invalid") from exc


class SupportRequestPayload(BaseModel):
    subject: str
    body: str
    contact_email: str | None = None
    app_version: str = ""


class SupportRequestResponse(BaseModel):
    message: str


@app.post("/support/contact", response_model=SupportRequestResponse)
@limiter.limit("5/hour", key_func=user_or_ip_key)
async def submit_support_request(
    request: Request,
    payload: SupportRequestPayload,
    user_id: int = Depends(get_current_user_id),
    session: Session = Depends(get_session),
):
    """Forward in-app support form to support@ciloria.com via SendGrid (no Zoho)."""
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="User not found.")

    subject = (payload.subject or "").strip()
    body = (payload.body or "").strip()
    if len(subject) < 3:
        raise api_error(status.HTTP_400_BAD_REQUEST, "support_subject_required")
    if len(body) < 10:
        raise api_error(status.HTTP_400_BAD_REQUEST, "support_details_required")

    contact = (payload.contact_email or user.email or "").strip()
    if "@" not in contact:
        raise api_error(status.HTTP_400_BAD_REQUEST, "support_email_invalid")

    from lib.services.email_service import send_support_request_email

    tier = effective_tier(user)
    sent = await send_support_request_email(
        subject=subject[:200],
        body=body[:4000],
        user_email=contact,
        subscription_tier=tier,
        app_version=(payload.app_version or "").strip()[:40],
        user_name=user.full_name or "",
    )
    if not sent:
        raise api_error(status.HTTP_502_BAD_GATEWAY, "support_send_failed")

    return SupportRequestResponse(
        message="وصلتنا رسالتك، هنرد عليكِ خلال 24-48 ساعة على إيميلك 🌸",
    )


# Face-shape feature retired — endpoint kept only to return 410 Gone.
class FaceShapeResponse(BaseModel):
    shape: str
    confidence: int
    note: str = ""
    coins_awarded: int = 0
    first_time: bool = False
    accepted: bool = True


@app.post("/face-shape", response_model=FaceShapeResponse)
async def analyze_face_shape_endpoint(
    user_id: int = Depends(get_current_user_id),
):
    """Retired feature: no Gemini call and no database writes."""
    _ = user_id
    raise api_error(status.HTTP_410_GONE, "face_shape_unavailable")


# Tunable: reject visual skin-type results below this Gemini confidence (%).
SKIN_TYPE_MIN_CONFIDENCE = 60


class SkinTypeAnalyzeResponse(BaseModel):
    skin_type: str = ""
    sensitivity_level: str = ""
    confidence: int = 0
    note: str = ""
    accepted: bool = True
    source: str = "visual"


class SkinAttributesUpdate(BaseModel):
    skin_type: str
    sensitivity_level: str
    # PROMPT 55A — additive; when present, mode wins over sensitivity_level.
    sensitivity_mode: str | None = None
    sensitivity_triggers: list[str] | None = None
    language: str | None = None


# PROMPT 46 D3 — counter for deprecated selfie skin-type analyze (never log image bytes).
SKIN_TYPE_ANALYZE_DEPRECATED_CALLS = 0


@app.post("/skin-type/analyze", response_model=SkinTypeAnalyzeResponse, deprecated=True)
async def analyze_skin_type_endpoint(
    user_id: int = Depends(get_current_user_id),
    session: Session = Depends(get_session),
    image: UploadFile = File(...),
    language: str | None = Form(default=None),
):
    """DEPRECATED (PROMPT 40): kept for old APKs only.

    Classify skin type + sensitivity from a selfie (does not overwrite profile).
    New clients use the questionnaire path instead of this camera endpoint.
    See docs/DEPRECATIONS.md (proposed removal 2027-02-01).
    """
    global SKIN_TYPE_ANALYZE_DEPRECATED_CALLS
    SKIN_TYPE_ANALYZE_DEPRECATED_CALLS += 1
    logger.warning(
        "DEPRECATED endpoint POST /skin-type/analyze called (count=%s, user_id=%s)",
        SKIN_TYPE_ANALYZE_DEPRECATED_CALLS,
        user_id,
    )
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="User not found.")
    enforce_feature_access(session, user, "skin_type_detect", consume=False)

    _require_skin_profile(session, user_id)
    image_bytes = await image.read()
    if not image_bytes:
        raise api_error(status.HTTP_400_BAD_REQUEST, "empty_image")
    _enforce_max_image_size(image_bytes)

    mime_type = image.content_type or "image/jpeg"
    try:
        analysis = await asyncio.to_thread(
            analyze_skin_type,
            image_bytes,
            mime_type,
            resolve_request_language(language, user),
        )
    except Exception as exc:
        raise _http_502(exc, context="skin-type analyze_skin_type") from exc

    skin_type = str(analysis.get("skin_type") or "").strip().lower()
    sensitivity = str(analysis.get("sensitivity_level") or "").strip().lower()
    confidence = int(analysis.get("confidence") or 0)
    note = str(analysis.get("note") or "").strip()

    if confidence < SKIN_TYPE_MIN_CONFIDENCE:
        return SkinTypeAnalyzeResponse(
            skin_type="",
            sensitivity_level="",
            confidence=confidence,
            note=note,
            accepted=False,
            source="visual",
        )

    if skin_type not in SKIN_TYPE_IDS:
        skin_type = "normal"
    if sensitivity not in SENSITIVITY_LEVEL_IDS:
        sensitivity = "medium"

    tier = effective_tier(user)
    if tier in ("free", "standard"):
        increment_usage(
            session,
            user_id=user_id,
            feature="skin_type_detect",
            period="lifetime",
        )
    elif tier == "vip":
        increment_usage(
            session,
            user_id=user_id,
            feature="skin_type_detect",
            period="monthly",
        )

    return SkinTypeAnalyzeResponse(
        skin_type=skin_type,
        sensitivity_level=sensitivity,
        confidence=confidence,
        note=note,
        accepted=True,
        source="visual",
    )


@app.patch("/profile/skin-attributes", response_model=ProfileSaveResponse)
def update_skin_attributes(
    payload: SkinAttributesUpdate,
    user_id: int = Depends(get_current_user_id),
    session: Session = Depends(get_session),
):
    """Update skin_type + sensitivity (keeps cycle / age intact)."""
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="User not found.")

    skin_type = payload.skin_type.strip().lower()
    if skin_type not in SKIN_TYPE_IDS:
        raise api_error(status.HTTP_400_BAD_REQUEST, "invalid_skin_type")
    # Legacy path still validates sensitivity_level when mode is omitted.
    if payload.sensitivity_mode is None:
        sensitivity = payload.sensitivity_level.strip().lower()
        if sensitivity not in SENSITIVITY_LEVEL_IDS:
            raise api_error(status.HTTP_400_BAD_REQUEST, "invalid_sensitivity")

    skin_profile = session.exec(
        select(SkinProfile).where(SkinProfile.user_id == user_id)
    ).first()
    if skin_profile is None:
        raise api_error(status.HTTP_404_NOT_FOUND, "profile_not_found")

    skin_profile.skin_type = skin_type
    _apply_sensitivity_payload(skin_profile, payload)
    session.add(skin_profile)
    session.commit()
    session.refresh(skin_profile)

    cycle = _get_latest_cycle(session, user_id)
    if cycle is None:
        raise api_error(status.HTTP_404_NOT_FOUND, "cycle_data_missing")

    return ProfileSaveResponse(
        message="تم تحديث نوع البشرة والحساسية",
        profile=_build_profile_response(
            skin_profile,
            cycle,
            birth_date=user.birth_date,
        ),
    )


# Color-analysis feature retired — endpoint kept only to return 410 Gone.
class ColorAnalysisResponse(BaseModel):
    undertone: str = ""
    season_basic: str = ""
    season_detailed: str = ""
    confidence: int = 0
    coins_awarded: int = 0
    first_time: bool = False
    accepted: bool = True
    vip_details_locked: bool = False


@app.post("/color-analysis", response_model=ColorAnalysisResponse)
async def analyze_color_endpoint(
    user_id: int = Depends(get_current_user_id),
):
    """Retired feature: no Gemini call and no database writes."""
    _ = user_id
    raise api_error(status.HTTP_410_GONE, "color_analysis_unavailable")


class FaceScanResponse(BaseModel):
    face_scan_id: int
    acne_score: int
    pigmentation_score: int
    radiance_score: int
    overall_score: int
    estimated_skin_age: int = 0
    summary: str
    advice: str
    concerns: list[str] = []
    scan_date: datetime


@app.post("/api/v1/face-scan/analyze", response_model=FaceScanResponse)
async def analyze_face_scan(
    user_id: int = Depends(get_current_user_id),
    session: Session = Depends(get_session),
    image: UploadFile = File(...),
    language: str | None = Form(default=None),
):
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="User not found.")
    enforce_feature_access(session, user, "face_scan", consume=False)

    skin_profile = _require_skin_profile(session, user_id)
    image_bytes = await image.read()
    if not image_bytes:
        raise api_error(status.HTTP_400_BAD_REQUEST, "empty_image")
    _enforce_max_image_size(image_bytes)

    mime_type = image.content_type or "image/jpeg"
    try:
        analysis = await asyncio.to_thread(
            analyze_face_skin,
            image_bytes,
            mime_type,
            skin_profile.skin_type,
            resolve_request_language(language, user),
            getattr(user, "country", None) or "EG",
            first_name(user.full_name),
        )
    except Exception as exc:
        raise _http_502(exc, context="face-scan analyze_face_skin") from exc

    estimated_age = int(analysis.get("estimated_skin_age") or 0)
    if estimated_age < 14 or estimated_age > 80:
        estimated_age = 0

    from lib.services.concern_normalize import normalize_concerns

    row = FaceScan(
        user_id=user_id,
        acne_score=int(analysis.get("acne_score") or 0),
        pigmentation_score=int(analysis.get("pigmentation_score") or 0),
        radiance_score=int(analysis.get("radiance_score") or 0),
        overall_score=int(analysis.get("overall_score") or 0),
        estimated_skin_age=estimated_age,
        summary=str(analysis.get("summary") or ""),
        advice=str(analysis.get("advice") or ""),
        concerns=normalize_concerns(list(analysis.get("concerns") or [])),
    )
    session.add(row)
    session.commit()
    session.refresh(row)

    if effective_tier(user) == "standard":
        increment_usage(
            session,
            user_id=user_id,
            feature="face_scan",
            period="monthly",
        )

    try:
        run_in_award_session(
            on_scan_success,
            user_id=user_id,
            ref_id=f"face:{row.face_scan_id or 0}",
        )
    except Exception:
        logger.exception("points on face scan failed (non-fatal)")

    from lib.services.concern_normalize import normalize_concerns

    return FaceScanResponse(
        face_scan_id=row.face_scan_id or 0,
        acne_score=row.acne_score,
        pigmentation_score=row.pigmentation_score,
        radiance_score=row.radiance_score,
        overall_score=row.overall_score,
        estimated_skin_age=int(getattr(row, "estimated_skin_age", 0) or 0),
        summary=row.summary,
        advice=row.advice,
        concerns=normalize_concerns(list(row.concerns or [])),
        scan_date=row.scan_date,
    )


@app.get("/api/v1/face-scan/history", response_model=list[FaceScanResponse])
def face_scan_history(
    user: User = require_tier("standard"),
    session: Session = Depends(get_session),
):
    from lib.services.concern_normalize import normalize_concerns

    user_id = user.user_id or 0
    rows = session.exec(
        select(FaceScan)
        .where(FaceScan.user_id == user_id)
        .order_by(FaceScan.scan_date.desc())
        .limit(30)
    ).all()
    return [
        FaceScanResponse(
            face_scan_id=row.face_scan_id or 0,
            acne_score=row.acne_score,
            pigmentation_score=row.pigmentation_score,
            radiance_score=row.radiance_score,
            overall_score=row.overall_score,
            estimated_skin_age=int(getattr(row, "estimated_skin_age", 0) or 0),
            summary=row.summary,
            advice=row.advice,
            concerns=normalize_concerns(list(row.concerns or [])),
            scan_date=row.scan_date,
        )
        for row in rows
    ]


class TreatmentCourseProductOut(BaseModel):
    product_name: str
    brand: str
    reason: str


class TreatmentCourseRecommendRequest(BaseModel):
    overall_score: int
    acne_score: int
    pigmentation_score: int
    radiance_score: int
    summary: str = ""
    concerns: list[str] = []
    language: str | None = None


class TreatmentCourseRecommendResponse(BaseModel):
    course_title: str
    focus: str
    products: list[TreatmentCourseProductOut]
    duration_days: int = 15


@app.post(
    "/api/v1/treatment-course/recommend",
    response_model=TreatmentCourseRecommendResponse,
)
async def treatment_course_recommend(
    payload: TreatmentCourseRecommendRequest,
    user_id: int = Depends(get_current_user_id),
    session: Session = Depends(get_session),
):
    """VIP-only: 1–2 product treatment course from a face-scan result."""
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="User not found.")
    enforce_feature_access(session, user, "treatment_course", consume=False)
    skin_profile = _require_skin_profile(session, user_id)

    try:
        data = await asyncio.to_thread(
            recommend_treatment_course,
            skin_type=skin_profile.skin_type,
            overall_score=payload.overall_score,
            acne_score=payload.acne_score,
            pigmentation_score=payload.pigmentation_score,
            radiance_score=payload.radiance_score,
            summary=payload.summary,
            concerns=payload.concerns,
            language=resolve_request_language(payload.language, user),
            country_code=getattr(user, "country", None) or "EG",
            user_name=first_name(user.full_name),
        )
    except Exception as exc:
        raise _http_502(exc, context="treatment-course recommend") from exc

    products_raw = list(data.get("products") or [])[:2]
    products = [
        TreatmentCourseProductOut(
            product_name=str(item.get("product_name") or ""),
            brand=str(item.get("brand") or ""),
            reason=str(item.get("reason") or ""),
        )
        for item in products_raw
        if isinstance(item, dict) and str(item.get("product_name") or "").strip()
    ]
    if not products:
        raise api_error(status.HTTP_502_BAD_GATEWAY, "treatment_suggest_failed")

    return TreatmentCourseRecommendResponse(
        course_title=str(data.get("course_title") or "15-day glow course"),
        focus=str(data.get("focus") or ""),
        products=products,
        duration_days=15,
    )


# ---------------------------------------------------------------------------
# Care course (كورس عناية) — PROMPT 43A — not the VIP product course
# ---------------------------------------------------------------------------


class CareCourseStartRequest(BaseModel):
    # Optional; when omitted, type is derived from the latest face-scan score.
    course_type: str | None = None
    language: str | None = None


class CareCourseOut(BaseModel):
    id: int
    type: str
    status: str
    start_at: str | None = None
    duration_weeks: int
    duration_days: int = 0
    current_day: int = 1
    current_week: int = 1
    progress: dict = {}
    focus: list = []
    linked_face_scan_id: int | None = None
    title: str | None = None
    weekly_outline: list = []
    cautions: list = []
    rescan_checkpoint_week: int | None = None
    repeating: bool = False
    disclaimer: str | None = None


@app.post("/api/v1/care-course/start", response_model=CareCourseOut)
def care_course_start(
    payload: CareCourseStartRequest,
    user_id: int = Depends(get_current_user_id),
    session: Session = Depends(get_session),
):
    """PROMPT 46: creates/replaces the active course from the latest face scan."""
    from lib.services.care_course_flags import care_course_enabled

    if not care_course_enabled():
        raise api_error(status.HTTP_503_SERVICE_UNAVAILABLE, "feature_disabled")
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="User not found.")
    language = resolve_request_language(payload.language, user)
    try:
        row = start_care_course(
            session,
            user_id=user_id,
            course_type=payload.course_type,
            language=language,
            cycle_phase=_user_cycle_phase(session, user_id),
            replace_active=True,
        )
    except RuntimeError as exc:
        code = str(exc)
        if code == "care_course_face_scan_required":
            raise api_error(status.HTTP_404_NOT_FOUND, code) from exc
        if code == "care_course_type_invalid":
            raise api_error(status.HTTP_400_BAD_REQUEST, code) from exc
        raise
    return CareCourseOut(**course_to_dict(row))


@app.get("/api/v1/care-course/current", response_model=CareCourseOut | None)
def care_course_current(
    user_id: int = Depends(get_current_user_id),
    session: Session = Depends(get_session),
):
    from lib.services.care_course_flags import care_course_enabled

    if not care_course_enabled():
        raise api_error(status.HTTP_503_SERVICE_UNAVAILABLE, "feature_disabled")
    row = get_active_course(session, user_id)
    if row is None:
        return None
    return CareCourseOut(**course_to_dict(row))


@app.post("/api/v1/care-course/{course_id}/stop", response_model=CareCourseOut)
def care_course_stop(
    course_id: int,
    user_id: int = Depends(get_current_user_id),
    session: Session = Depends(get_session),
):
    from lib.services.care_course_flags import care_course_enabled

    if not care_course_enabled():
        raise api_error(status.HTTP_503_SERVICE_UNAVAILABLE, "feature_disabled")
    try:
        row = set_course_status(
            session, user_id=user_id, course_id=course_id, status="stopped"
        )
    except RuntimeError as exc:
        raise api_error(status.HTTP_404_NOT_FOUND, "care_course_not_found") from exc
    return CareCourseOut(**course_to_dict(row))


@app.post("/api/v1/care-course/{course_id}/complete", response_model=CareCourseOut)
def care_course_complete(
    course_id: int,
    user_id: int = Depends(get_current_user_id),
    session: Session = Depends(get_session),
):
    from lib.services.care_course_flags import care_course_enabled

    if not care_course_enabled():
        raise api_error(status.HTTP_503_SERVICE_UNAVAILABLE, "feature_disabled")
    try:
        row = set_course_status(
            session, user_id=user_id, course_id=course_id, status="completed"
        )
    except RuntimeError as exc:
        raise api_error(status.HTTP_404_NOT_FOUND, "care_course_not_found") from exc
    return CareCourseOut(**course_to_dict(row))


# ---------------------------------------------------------------------------
# Ingredient conflict checker (all tiers; VIP full / others basic)
# ---------------------------------------------------------------------------


class ConflictProductInput(BaseModel):
    name: str
    ingredients_text: str = ""


class ConflictCheckRequest(BaseModel):
    products: list[ConflictProductInput]
    language: str | None = None
    include_scan_history: bool = False


class ConflictCheckResponse(BaseModel):
    conflicts: list[IngredientConflictWarning] = []
    conflicts_basic: list[IngredientConflictBasicWarning] = []
    is_vip: bool = False
    # Backward-compatible alias for older clients.
    is_luxury: bool = False
    # Coverage honesty: how many routine/request products had real INCI.
    checked_count: int = 0
    skipped_count: int = 0
    skipped_names: list[str] = []


@app.post("/api/v1/conflicts/check", response_model=ConflictCheckResponse)
def check_ingredient_conflicts(
    payload: ConflictCheckRequest,
    user: User = require_feature("ingredient_conflict", consume=True),
    session: Session = Depends(get_session),
):
    user_id = user.user_id or 0
    products, routine_slots, skipped_names = _resolve_conflict_check_products(
        session,
        user_id,
        payload.products,
        include_scan_history=payload.include_scan_history,
    )
    checked_count = len(products)
    skipped_count = len(skipped_names)

    if checked_count < 1 and skipped_count < 1:
        raise api_error(status.HTTP_400_BAD_REQUEST, "conflicts_need_product")

    response_language = resolve_request_language(payload.language, user)
    if checked_count < 1:
        # All named products lacked INCI — honest empty result, not a hard error.
        is_vip = effective_tier(user) == "vip"
        return ConflictCheckResponse(
            conflicts=[],
            conflicts_basic=[],
            is_vip=is_vip,
            is_luxury=is_vip,
            checked_count=0,
            skipped_count=skipped_count,
            skipped_names=skipped_names,
        )

    raw = conflict_checker_service.check_products(
        products,
        language=response_language,
        routine_slots=routine_slots or None,
    )
    full = [IngredientConflictWarning.model_validate(item) for item in raw]
    vip_conflicts, basic_conflicts = _tier_conflict_payload(
        user, full, language=response_language
    )
    is_vip = effective_tier(user) == "vip"
    return ConflictCheckResponse(
        conflicts=vip_conflicts,
        conflicts_basic=basic_conflicts,
        is_vip=is_vip,
        is_luxury=is_vip,
        checked_count=checked_count,
        skipped_count=skipped_count,
        skipped_names=skipped_names,
    )


# ---------------------------------------------------------------------------
# Paymob payments (test/live via env)
# ---------------------------------------------------------------------------


class CreateCheckoutRequest(BaseModel):
    user_id: int | None = None
    plan_type: str  # standard | vip (legacy: luxury)
    billing_period: str = "monthly"  # monthly | yearly
    payment_method: str = "card"  # card | wallet


class CreateCheckoutResponse(BaseModel):
    iframe_url: str
    order_id: int
    merchant_order_id: str
    amount_cents: int
    currency: str
    plan_type: str
    billing_period: str


class SubscriptionStatusResponse(BaseModel):
    is_premium: bool
    subscription_tier: str
    subscription_expires_at: datetime | None = None


def _activate_user_subscription(
    session: Session,
    *,
    user_id: int,
    plan_type: str,
    billing_period: str = "monthly",
) -> User:
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found.")

    plan = normalize_plan_type(plan_type)
    days = 365 if billing_period.lower() in {"yearly", "year", "annual"} else 30
    expires = datetime.now(timezone.utc) + timedelta(days=days)

    user.is_premium = True
    user.subscription_tier = plan
    user.subscription_expires_at = expires
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def _get_order_by_transaction_id(
    session: Session, transaction_id: str
) -> PaymentOrder | None:
    """Look up ANY order (regardless of merchant_order_id) already marked
    paid with this exact Paymob transaction id — closes the replay gap
    where a captured valid webhook body could be resubmitted with a
    different (same-amount) merchant_order_id to activate a second order."""
    if not transaction_id:
        return None
    return session.exec(
        select(PaymentOrder).where(
            PaymentOrder.paymob_transaction_id == transaction_id,
            PaymentOrder.status == "paid",
        )
    ).first()


def _get_order_by_merchant_id(
    session: Session, merchant_order_id: str
) -> PaymentOrder | None:
    if not merchant_order_id:
        return None
    return session.exec(
        select(PaymentOrder).where(
            PaymentOrder.merchant_order_id == merchant_order_id
        )
    ).first()


@app.post("/api/v1/payments/create-checkout", response_model=CreateCheckoutResponse)
@limiter.limit("10/minute", key_func=user_or_ip_key)
def create_checkout(
    request: Request,
    payload: CreateCheckoutRequest,
    user_id: int = Depends(get_current_user_id),
    session: Session = Depends(get_session),
):
    if payload.user_id is not None and payload.user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="user_id does not match the authenticated user.",
        )

    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found.")

    try:
        checkout = paymob_service.create_checkout(
            user_id=user_id,
            plan_type=payload.plan_type,
            billing_period=payload.billing_period,
            email=user.email,
            full_name=user.full_name,
            payment_method=payload.payment_method,
        )
    except PaymobServiceError as exc:
        raise _http_502(exc, context="paymob create_checkout") from exc

    # Persist the order server-side BEFORE redirecting to Paymob. The webhook
    # will only trust amount/plan/user_id from this row — never from the
    # merchant_order_id string or the callback payload directly.
    order = PaymentOrder(
        user_id=user_id,
        merchant_order_id=checkout["merchant_order_id"],
        paymob_order_id=str(checkout.get("order_id") or ""),
        plan_type=checkout["plan_type"],
        billing_period=checkout["billing_period"],
        amount_cents=int(checkout["amount_cents"]),
        currency=str(checkout.get("currency") or "EGP"),
        status="pending",
    )
    session.add(order)
    session.commit()

    return CreateCheckoutResponse(**checkout)


@app.get("/api/v1/payments/subscription-status", response_model=SubscriptionStatusResponse)
def subscription_status(
    user_id: int = Depends(get_current_user_id),
    session: Session = Depends(get_session),
):
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found.")

    expires = user.subscription_expires_at
    is_premium = bool(user.is_premium)
    if is_premium and expires is not None:
        exp = expires if expires.tzinfo else expires.replace(tzinfo=timezone.utc)
        if exp <= datetime.now(timezone.utc):
            user.is_premium = False
            user.subscription_tier = "free"
            user.subscription_expires_at = None
            session.add(user)
            session.commit()
            session.refresh(user)
            is_premium = False

    return SubscriptionStatusResponse(
        is_premium=is_premium,
        subscription_tier=user.subscription_tier or "free",
        subscription_expires_at=user.subscription_expires_at,
    )


def _paymob_truthy(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"true", "1", "yes"}


def _payment_return_html(*, success: bool, message: str) -> HTMLResponse:
    title = "تم الدفع بنجاح" if success else "لم يكتمل الدفع"
    color = "#2e7d32" if success else "#c62828"
    body = f"""<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{title}</title>
  <style>
    body {{ font-family: sans-serif; background: #faf7f2; color: #222;
           display:flex; align-items:center; justify-content:center;
           min-height:100vh; margin:0; padding:24px; text-align:center; }}
    .card {{ max-width: 420px; }}
    h1 {{ color: {color}; font-size: 1.4rem; }}
    p {{ color: #555; line-height: 1.6; }}
  </style>
</head>
<body>
  <div class="card">
    <h1>{title}</h1>
    <p>{message}</p>
  </div>
</body>
</html>"""
    return HTMLResponse(content=body)


@app.get("/api/v1/payments/return")
def paymob_return(
    request: Request,
    session: Session = Depends(get_session),
):
    """
    Browser redirect after Paymob iframe payment (Transaction Response Callback).

    SECURITY: this path NEVER activates a subscription. It is purely
    informational for the user while she's redirected back from the iframe.
    Any HMAC that is missing or invalid is rejected outright — a missing
    `hmac` no longer bypasses verification. Real activation only happens in
    `paymob_callback` (the server-to-server webhook) after full HMAC +
    amount/plan/user matching against the order created in create_checkout.
    """
    query = dict(request.query_params)
    received_hmac = str(query.get("hmac") or "")

    if not received_hmac or not paymob_service.verify_redirect_hmac(
        query, received_hmac
    ):
        logger.warning("Paymob return HMAC missing or invalid — rejecting.")
        return _payment_return_html(
            success=False,
            message="تعذر التحقق من نتيجة الدفع. أغلقي الصفحة وحاولي مرة أخرى.",
        )

    success = _paymob_truthy(query.get("success")) and not _paymob_truthy(
        query.get("pending")
    )
    if not success:
        return _payment_return_html(
            success=False,
            message="لم تكتمل عملية الدفع. يمكنك المحاولة مرة أخرى من التطبيق.",
        )

    # Reflect the *stored* order status (set only by the webhook) — never
    # trust or act on query params here.
    merchant_order_id = str(query.get("merchant_order_id") or "")
    order = _get_order_by_merchant_id(session, merchant_order_id)
    if order is not None and order.status == "paid":
        return _payment_return_html(
            success=True,
            message="اشتراكك تفعّل. يمكنك الرجوع للتطبيق الآن.",
        )
    return _payment_return_html(
        success=True,
        message="تم استلام الدفع. جاري تأكيد الاشتراك…",
    )


@app.post("/api/v1/payments/paymob-callback")
async def paymob_callback(
    request: Request,
    hmac: str | None = Query(default=None),
    session: Session = Depends(get_session),
):
    """
    Paymob transaction webhook — the ONLY path that activates a subscription.

    Security checks (in order):
    1. Reject if HMAC is missing or invalid (100% required — no bypass).
    2. Look up the order WE created in create_checkout by merchant_order_id
       (never trust the plan/user parsed from the string alone).
    3. Reject if the webhook's amount_cents doesn't match the stored order
       (defends against a tampered merchant_order_id / amount mismatch).
    4. Reject replay: if this exact Paymob transaction id was already
       processed, or the order is already "paid", do nothing again.
    """
    body: dict[str, Any] = await request.json()
    obj = body.get("obj") if isinstance(body.get("obj"), dict) else body
    received_hmac = hmac or request.query_params.get("hmac") or ""

    if not received_hmac or not paymob_service.verify_hmac(obj, received_hmac):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing Paymob HMAC.",
        )

    success = _paymob_truthy(obj.get("success")) and not _paymob_truthy(
        obj.get("pending")
    )
    if not success:
        return {"ok": True, "activated": False, "reason": "payment_not_successful"}

    order_obj = obj.get("order") or {}
    merchant_order_id = str(
        order_obj.get("merchant_order_id") or obj.get("merchant_order_id") or ""
    )
    order = _get_order_by_merchant_id(session, merchant_order_id)
    if order is None:
        logger.warning(
            "Paymob webhook: no matching stored order for merchant_order_id=%s",
            merchant_order_id,
        )
        return {"ok": True, "activated": False, "reason": "unknown_merchant_order"}

    transaction_id = str(obj.get("id") or "")

    # Replay protection: same order already activated, or same transaction
    # id already processed on THIS order — do not touch the subscription
    # again.
    if order.status == "paid" or (
        transaction_id and order.paymob_transaction_id == transaction_id
    ):
        return {
            "ok": True,
            "activated": False,
            "reason": "already_processed",
        }

    # Global replay protection: merchant_order_id is not part of Paymob's
    # HMAC-signed payload, so a captured valid webhook (real amount + real
    # signature) could otherwise be resubmitted with a different
    # merchant_order_id pointing at another same-amount order. Reject if
    # this transaction id has already paid out ANY order.
    if transaction_id and _get_order_by_transaction_id(session, transaction_id):
        logger.warning(
            "Paymob webhook: transaction_id %s already used to activate a "
            "different order — rejecting possible replay for %s",
            transaction_id,
            merchant_order_id,
        )
        return {
            "ok": True,
            "activated": False,
            "reason": "already_processed",
        }

    # Amount-tamper protection: the webhook's amount must match what we
    # priced at checkout time for this exact order.
    webhook_amount = obj.get("amount_cents")
    try:
        webhook_amount_cents = int(webhook_amount)
    except (TypeError, ValueError):
        webhook_amount_cents = None
    if webhook_amount_cents is None or webhook_amount_cents != order.amount_cents:
        logger.warning(
            "Paymob webhook amount mismatch for order %s: got %s expected %s",
            merchant_order_id,
            webhook_amount,
            order.amount_cents,
        )
        return {"ok": True, "activated": False, "reason": "amount_mismatch"}

    # Account deletion de-identifies payment rows (user_id=NULL). Do not
    # attempt to activate a subscription for a purged account.
    if order.user_id is None:
        return {
            "ok": True,
            "activated": False,
            "reason": "order_deidentified",
        }

    user = _activate_user_subscription(
        session,
        user_id=order.user_id,
        plan_type=order.plan_type,
        billing_period=order.billing_period,
    )

    order.status = "paid"
    order.paymob_transaction_id = transaction_id
    order.paid_at = datetime.now(timezone.utc)
    session.add(order)
    session.commit()

    return {
        "ok": True,
        "activated": True,
        "user_id": user.user_id,
        "subscription_tier": user.subscription_tier,
        "subscription_expires_at": user.subscription_expires_at,
        "is_premium": user.is_premium,
    }


# ---------------------------------------------------------------------------
# Account deletion (Apple / Google requirement)
# ---------------------------------------------------------------------------


class DeleteAccountRequest(BaseModel):
    password: str = Field(..., min_length=1)
    confirm: bool = False


@app.delete("/api/v1/account", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(
    payload: DeleteAccountRequest,
    user_id: int = Depends(get_token_user_id),
    session: Session = Depends(get_session),
):
    """Permanently delete the authenticated account.

    Requires password re-entry and ``confirm=true``. Idempotent: if the user
    row is already gone, returns 204. After purge, JWTs fail on other routes
    because ``get_current_user_id`` requires the user row to exist.

    Store subscriptions (future billing) are NOT cancelled here — UI must warn.
    """
    if payload.confirm is not True:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="confirm_required",
        )

    user = session.get(User, user_id)
    if user is None:
        # Already deleted — idempotent success (token still decodes).
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    if not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="wrong_password",
        )

    try:
        purge_user_data(session, user_id, commit=False)
        session.commit()
    except Exception:
        session.rollback()
        logger.exception("account deletion failed user_id=%s", user_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="deletion_failed",
        ) from None

    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# Chat v2 — AI replies (UTC daily quota via FeatureUsage + reserve-then-settle)
# ---------------------------------------------------------------------------
# Day boundary: UTC midnight (same as FeatureUsage._period_key_daily).
# Client should show resets_at in the user's local timezone.
# Free = locked; Standard = 3/day; VIP = 20/day (FEATURE_POLICIES["ai_chat"]).
# A "reply" that consumes quota = one successful assistant answer after reserve.
# Errors / timeouts / safety blocks / fallbacks / distress support release or
# never reserve — they do not consume.


class ChatSuggestedQuestion(BaseModel):
    code: str
    text: str


class ChatStatusResponse(BaseModel):
    allowed: bool
    tier: str
    daily_limit: int
    used: int
    remaining: int
    resets_at: str  # ISO-8601 UTC
    required_tier: str | None = None
    # Documented for clients: quota day is UTC, not device-local checklist day.
    day_boundary: str = "utc"
    # PROMPT 34A — deterministic greeting when context_type is supplied (no quota).
    greeting: str | None = None
    suggested_questions: list[ChatSuggestedQuestion] | None = None
    greeting_context_type: str | None = None


class ChatContextIn(BaseModel):
    """Additive feature context. Old APKs omit this and keep using source/context_id."""

    type: str
    id: int | None = None


class ChatSendRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=CHAT_MAX_INPUT_CHARS)
    language: str | None = None
    source: str = "home"
    # Optional id that MUST belong to the auth user for face_scan/product_scan/
    # treatment. Kept for old APKs.
    context_id: int | None = None
    # PROMPT 34A — preferred over source when present.
    context: ChatContextIn | None = None
    # Whitelisted, size-capped client hints only (routine summary, hub, tip…).
    client_context: dict | None = None


class ChatSendResponse(BaseModel):
    reply: str
    remaining: int
    daily_limit: int
    message_id: int | None = None
    phase: str = "normal"
    consumed: bool = True
    kind: str = "chat"  # chat | distress_support
    # PROMPT 55C — dual bubbles when the model returned m1+m2; else [reply].
    messages: list[str] = []


class ChatHistoryItem(BaseModel):
    message_id: int
    role: str
    text: str
    source: str
    created_at: datetime


def _chat_quota_snapshot(session: Session, user: User) -> ChatStatusResponse:
    """Quota status without consuming. Limit-reached ≠ tier-locked."""
    tier = effective_tier(user)
    resets = utc_day_resets_at().isoformat().replace("+00:00", "Z")
    limit = daily_limit_for(user, CHAT_FEATURE)

    # Free (or unknown) tier: forbidden policy → no numeric daily_limit.
    if limit is None:
        return ChatStatusResponse(
            allowed=False,
            tier=tier,
            daily_limit=0,
            used=0,
            remaining=0,
            resets_at=resets,
            required_tier="standard",
        )

    daily_limit = int(limit)
    used = get_daily_usage_count(
        session, user_id=user.user_id or 0, feature=CHAT_FEATURE
    )
    remaining = max(0, daily_limit - used)
    return ChatStatusResponse(
        allowed=remaining > 0,
        tier=tier,
        daily_limit=daily_limit,
        used=used,
        remaining=remaining,
        resets_at=resets,
        required_tier=None,
    )


@app.get("/api/v1/chat/status", response_model=ChatStatusResponse)
def chat_status(
    user_id: int = Depends(get_current_user_id),
    session: Session = Depends(get_session),
    context_type: str | None = Query(default=None),
    context_id: int | None = Query(default=None),
    language: str | None = Query(default=None),
):
    """Quota snapshot. Optional context_type → deterministic greeting (no quota)."""
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="User not found.")
    snap = _chat_quota_snapshot(session, user)
    if context_type:
        lang = normalize_context_language(
            language or resolve_request_language(None, user)
        )
        payload = parse_context_payload(
            {"type": context_type, "id": context_id},
            fallback_source=context_type,
            fallback_id=context_id,
        )
        # PROMPT 35B — ownership / existence / invalid type all collapse to the
        # same generic home greeting (no product name, no observable difference).
        from lib.services.chat_context import CONTEXT_TYPES, ChatContextPayload

        type_ok = (context_type or "").strip().lower() in CONTEXT_TYPES
        if not type_ok:
            payload = ChatContextPayload(type="home", id=None)
        elif payload.id is not None and payload.type in {
            "product_scan",
            "face_scan",
            "treatment",
            "course",
        }:
            try:
                resolve_context_id(
                    session,
                    user_id=user_id,
                    source=(
                        "product_scan"
                        if payload.type == "product_scan"
                        else "course"
                        if payload.type == "course"
                        else "face_scan"
                    ),
                    context_id=payload.id,
                )
            except PermissionError:
                # Foreign id and missing id share this path — generic only.
                payload = ChatContextPayload(type="home", id=None)
        obj_name = resolve_greeting_object_name(
            session, user, context=payload
        )
        greets = build_contextual_greeting(
            context_type=payload.type,
            object_name=obj_name,
            language=lang,
        )
        snap.greeting = greets["greeting"]
        snap.suggested_questions = [
            ChatSuggestedQuestion(code=q["code"], text=q["text"])
            for q in greets["suggested_questions"]
        ]
        snap.greeting_context_type = greets["context_type"]
    return snap


@app.get("/api/v1/chat/history", response_model=list[ChatHistoryItem])
def chat_history(
    limit: int = Query(default=12, ge=1, le=40),
    user_id: int = Depends(get_current_user_id),
    session: Session = Depends(get_session),
):
    rows = load_chat_history(session, user_id=user_id, limit=limit)
    return [
        ChatHistoryItem(
            message_id=row.message_id or 0,
            role=row.role,
            text=row.text,
            source=row.source,
            created_at=row.created_at,
        )
        for row in rows
    ]


@app.post("/api/v1/chat/messages", response_model=ChatSendResponse)
def chat_send(
    payload: ChatSendRequest,
    user_id: int = Depends(get_current_user_id),
    session: Session = Depends(get_session),
):
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="User not found.")

    message = (payload.message or "").strip()
    # Chat validation details were historically English machine codes. Keep that
    # for legacy requests with no language; localize only when language=ar|en
    # is explicit on the request (query / body / Accept-Language via middleware
    # is applied only when payload.language is set).
    _chat_lang_raw = (payload.language or "").strip()
    chat_err_lang = (
        "ar" if _chat_lang_raw.lower().startswith("ar") else "en"
    )
    if not message:
        raise api_error(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "message_required",
            language=chat_err_lang,
        )
    if len(message) > CHAT_MAX_INPUT_CHARS:
        raise api_error(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "message_too_long",
            language=chat_err_lang,
        )

    try:
        source = validate_source(payload.source)
    except ValueError:
        raise api_error(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "invalid_source",
            language=chat_err_lang,
        ) from None

    # Additive context object preferred; fall back to legacy source/context_id.
    ctx_payload = parse_context_payload(
        payload.context.model_dump() if payload.context is not None else None,
        fallback_source=source,
        fallback_id=payload.context_id,
    )
    # When context.type is a known source, align resolve_context_id source.
    resolve_source = (
        ctx_payload.type
        if ctx_payload.type in {
            "home",
            "owned_routine",
            "face_scan",
            "product_scan",
            "daily_tip",
            "treatment",
            "safety_hub",
            "course",
        }
        else source
    )
    try:
        source = validate_source(resolve_source)
    except ValueError:
        source = validate_source(payload.source)

    effective_context_id = (
        ctx_payload.id if ctx_payload.id is not None else payload.context_id
    )
    try:
        resolve_context_id(
            session,
            user_id=user_id,
            source=source,
            context_id=effective_context_id,
        )
    except PermissionError:
        raise api_error(
            status.HTTP_403_FORBIDDEN,
            "context_id_forbidden",
            language=chat_err_lang,
        ) from None

    client_ctx = whitelist_client_context(payload.client_context)

    # Distress / self-harm / eating / appearance / minor+strong actives:
    # canned reply, NO quota.
    skin_for_distress = session.exec(
        select(SkinProfile).where(SkinProfile.user_id == user_id)
    ).first()
    # Crisis / distress gate: canned reply, NO quota. Never log crisis message text.
    distress = detect_distress(
        message,
        age_range=(skin_for_distress.age_range if skin_for_distress else None),
        birth_date=getattr(user, "birth_date", None),
        country_code=getattr(user, "country", None),
        country_source=getattr(user, "country_source", None),
    )
    if distress is not None:
        if distress.category == "self_harm":
            # Do not print/log the user message text for crisis turns.
            print(
                f"[chat] crisis_gate user_id={user_id} category=self_harm "
                "(message redacted)"
            )
        snap = _chat_quota_snapshot(session, user)
        # Persist exchange for continuity; crisis message text is not logged above.
        assistant = persist_exchange(
            session,
            user_id=user_id,
            source=source,
            user_text=message,
            assistant_text=distress.reply,
        )
        return ChatSendResponse(
            reply=distress.reply,
            remaining=snap.remaining,
            daily_limit=snap.daily_limit,
            message_id=assistant.message_id,
            phase=_user_cycle_phase(session, user_id),
            consumed=False,
            kind=distress.kind,
            messages=[distress.reply] if distress.reply else [],
        )

    # Tier gate (Free → 403 FEATURE_LOCKED) without consuming.
    enforce_feature_access(session, user, CHAT_FEATURE, consume=False)

    limit = daily_limit_for(user, CHAT_FEATURE)
    if limit is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": FEATURE_LOCKED_CODE,
                "feature": CHAT_FEATURE,
                "required_tier": "standard",
                "message": FEATURE_LOCKED_CODE,
            },
        )

    try:
        acquire_chat_inflight(user_id)
    except ChatInFlightError:
        raise api_error(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "chat_in_flight",
            language=chat_err_lang,
        ) from None
    except ChatRateLimitError:
        raise api_error(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "chat_min_interval",
            language=chat_err_lang,
        ) from None

    reserved = False
    settled = False
    try:
        ok, used_after = try_reserve_daily_usage(
            session,
            user_id=user_id,
            feature=CHAT_FEATURE,
            limit=int(limit),
        )
        if not ok:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": FEATURE_LIMIT_CODE,
                    "feature": CHAT_FEATURE,
                    "required_tier": "vip",
                    "limit": int(limit),
                    "message": FEATURE_LIMIT_CODE,
                },
            )
        reserved = True

        try:
            reply = generate_settled_reply(
                session,
                user,
                message=message,
                language=resolve_request_language(payload.language, user),
                source=source,
                context_id=effective_context_id,
                context={"type": ctx_payload.type, "id": ctx_payload.id},
                client_context=client_ctx,
            )
        except Exception as exc:
            # Release reservation on Gemini failure / phase fallback / empty.
            release_daily_usage(
                session, user_id=user_id, feature=CHAT_FEATURE
            )
            reserved = False
            raise _http_502(exc, context="chat generate_settled_reply") from exc

        # generate_settled_reply still returns str; dual bubbles live on the module.
        reply_text = reply if isinstance(reply, str) else str(reply)
        last_msgs = list(getattr(ai_service, "_last_chat_messages", None) or [])
        if (
            len(last_msgs) == 2
            and str(last_msgs[0] or "").strip()
            and str(last_msgs[1] or "").strip()
            and reply_text.strip() == f"{last_msgs[0]}\n\n{last_msgs[1]}".strip()
        ):
            messages = [str(last_msgs[0]).strip(), str(last_msgs[1]).strip()]
        elif len(last_msgs) == 1 and str(last_msgs[0] or "").strip() == reply_text.strip():
            messages = [reply_text]
        else:
            messages = [reply_text] if reply_text else []

        assistant = persist_exchange(
            session,
            user_id=user_id,
            source=source,
            user_text=message,
            assistant_text=reply_text,
            assistant_texts=messages if len(messages) == 2 else None,
        )
        settled = True
        remaining = max(0, int(limit) - int(used_after))
        return ChatSendResponse(
            reply=reply_text,
            remaining=remaining,
            daily_limit=int(limit),
            message_id=assistant.message_id,
            phase=_user_cycle_phase(session, user_id),
            consumed=True,
            kind="chat",
            messages=messages,
        )
    finally:
        if reserved and not settled:
            try:
                release_daily_usage(
                    session, user_id=user_id, feature=CHAT_FEATURE
                )
            except Exception:
                logger.exception("chat quota release failed user_id=%s", user_id)
        release_chat_inflight(user_id, mark_sent=settled)


# ---------------------------------------------------------------------------
# Promo / beta invite codes — server-authoritative only.
# ---------------------------------------------------------------------------

# Configurable via Railway env var without needing a mobile app release.
PROMO_BETA_CODE = os.environ.get("PROMO_BETA_CODE", "SERABETA3M").strip().upper()
PROMO_BETA_DURATION_DAYS = 90


class PromoRedeemRequest(BaseModel):
    code: str


class PromoRedeemResponse(BaseModel):
    activated: bool
    already_redeemed: bool = False
    subscription_tier: str
    subscription_expires_at: datetime | None = None


@app.post("/api/v1/promo/redeem", response_model=PromoRedeemResponse)
def redeem_promo_code(
    payload: PromoRedeemRequest,
    user_id: int = Depends(get_current_user_id),
    session: Session = Depends(get_session),
):
    """
    Activates a promo/beta code entirely server-side. The mobile app never
    validates or unlocks anything locally — it only calls this endpoint and
    reflects whatever the server confirms via subscription-status.
    """
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="User not found.")

    code = (payload.code or "").strip().upper()
    if not code or not PROMO_BETA_CODE or code != PROMO_BETA_CODE:
        raise api_error(status.HTTP_400_BAD_REQUEST, "promo_code_invalid")

    already = session.exec(
        select(PromoRedemption).where(
            PromoRedemption.user_id == user_id,
            PromoRedemption.code == code,
        )
    ).first()
    if already is not None:
        return PromoRedeemResponse(
            activated=False,
            already_redeemed=True,
            subscription_tier=user.subscription_tier or "free",
            subscription_expires_at=user.subscription_expires_at,
        )

    expires = datetime.now(timezone.utc) + timedelta(days=PROMO_BETA_DURATION_DAYS)
    user.is_premium = True
    user.subscription_tier = "vip"
    user.subscription_expires_at = expires
    session.add(user)
    session.add(PromoRedemption(user_id=user_id, code=code))
    session.commit()
    session.refresh(user)

    return PromoRedeemResponse(
        activated=True,
        subscription_tier=user.subscription_tier,
        subscription_expires_at=user.subscription_expires_at,
    )


if __name__ == "__main__":
    import os

    import uvicorn

    port = int(os.environ.get("PORT", "8000"))
    uvicorn.run("main:app", host="0.0.0.0", port=port)
