# PROMPT 46 — STEP 0 BASELINE (do not treat as final)

Recorded before Part A–E changes. Local only.

## Care-course inventory

### nadara_core
- `main.py` — POST `/api/v1/care-course/start`, GET `/api/v1/care-course/current`, POST `/api/v1/care-course/{id}/stop`, POST `/api/v1/care-course/{id}/complete`
- `models.py` — `UserCourse`
- `database.py` — table create
- `lib/services/care_course_builder.py` — plan builder
- `lib/services/care_course_service.py` — start/current/stop helpers
- `lib/services/api_errors.py` — care_course_* codes
- `lib/services/user_data_purge.py` — wipe
- `lib/services/chat_context.py` — `build_course_section`
- `lib/services/chat_service.py` — source `course`
- tests: `test_prompt43a_care_course_*.py`

### nadara_mobile
- `lib/models/care_course.dart`
- `lib/utils/care_course_planner.dart` (LOCAL planner — to delete)
- `lib/providers/care_course_provider.dart`
- screens/widgets: care_course_screen, cta_row, preview_sheet, home_card; face_scan/home integrations
- `lib/utils/chat_context_builders.dart` — `buildCareCourseChatContext`
- l10n `careCourse*` / `notifCareCourse*`
- `test/prompt43b_care_course_test.dart`

## Suite counts

| Suite | Result |
|-------|--------|
| core `pytest -q` | **390 tests**, **1 failed** (`test_chat_v2.py::test_parallel_at_remaining_one` flake), **0 skipped** → **389 passed** |
| mobile `flutter test` | **268 passed, 11 failed** (chat_error_api_test + 7 more) |
| mobile `flutter analyze` | **24 issues** (info/warning; no fatal summary beyond that) |
| mobile contrast (`tools/_verify_contrast.py`) | **0 FAIL** under 4.5 |
