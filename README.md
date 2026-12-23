# Forma AI — Backend

FastAPI backend for **Forma AI** (repo: smart-fitness-backend), graduation project 2025–2026, supervised by Dr. Nehal Tarek Hassan. Team includes Mohamed Walied Boraiy. Supabase Auth +
profiles/onboarding, Home/Gym recommendation + ML progression, nutrition,
bilingual RAG chatbot, and real-time MediaPipe pose tracking (16 exercises)
over WebSocket.

## Run locally

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r requirements-server.txt   # Linux/server deps
cp .env.example .env                                # fill in your own values
.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1
```

- Health: `GET /health` · Readiness: `GET /ready` · Docs: `GET /docs`
- Exercises (public): `GET /api/v1/live/exercises`, `GET /api/v1/live/info`
  (the WebSocket URL is derived from `PUBLIC_BASE_URL` or the request Host —
  it is never hardcoded to localhost).

`requirements.txt` = server deps + desktop-only audio (`pyttsx3`,
`sounddevice`, `soundfile`) for local Windows CV experiments.
`requirements-server.txt` is the pinned Linux set used by Docker/Render/Railway.
`requirements-dev.txt` adds test tools.

## Auth & ownership

- Personal endpoints (profile, onboarding, saved plans, feedback/preferences
  history, workout/pose lists, AI history) require
  `Authorization: Bearer <Supabase access_token>`. Tokens are verified against
  the project JWKS derived from `SUPABASE_URL` (legacy HS256 via
  `SUPABASE_JWT_SECRET`). If auth is not configured they fail closed (503);
  `/health` and the exercise catalog stay public.
- A signed-in user can only access their own data (`user_id=all`, substring
  matching, and cross-user ids are rejected — plans are filtered in the DB).
- Demo compute endpoints (recommend, chat, live CV, nutrition, ML predict)
  accept an optional token. Guests may use them while
  `ALLOW_ANONYMOUS_DEMO=true`, but a guest's claimed `user_id` is ignored.
  Set `ALLOW_ANONYMOUS_DEMO=false` in production to require auth everywhere.
- WebSocket: Bearer header, or `?access_token=` for clients that cannot set
  headers. `POST /api/v1/rec/ml/train` is disabled unless
  `ENABLE_ML_TRAINING=true` and the caller is signed in.
- Signup/login keys: with `SUPABASE_ANON_KEY` (publishable key) set, the
  public Auth endpoints use it; with only `SUPABASE_URL` + `SUPABASE_KEY`
  (server/secret key) signup creates an already-confirmed user via
  `auth.admin.create_user(email_confirm=true)` and then obtains a real
  session (password grant, falling back to an admin magic-link
  `generate_link` + `verify_otp` exchange for that just-created account).
  Login always verifies the password via `sign_in_with_password` and never
  mints a session from a generated link. Auth calls always use fresh
  clients so a user session can never pollute the shared server-key
  database client. Errors are stable codes (`email_already_registered`,
  `weak_password`, `email_not_confirmed`, `invalid_credentials`, …) with
  bilingual English/Arabic messages.
- Profile journey: `POST /api/v1/auth/signup|login` →
  `needs_onboarding`/`onboarding_complete` → `POST /api/v1/auth/onboarding`
  (with `training_location`: `home`|`gym`, `training_days`) →
  `GET /api/v1/auth/profile/me`, `PUT|PATCH /api/v1/auth/profile/me`
  (partial update incl. home/gym preference).

## Environment variables (names only)

`SUPABASE_URL`, `SUPABASE_KEY` (server/secret key — never ship to clients),
`SUPABASE_ANON_KEY`, `SUPABASE_JWT_SECRET` (legacy HS256 only),
`SUPABASE_JWKS_URL`, `SUPABASE_JWT_ISSUER`, `SUPABASE_JWT_AUDIENCE`,
`PUBLIC_BASE_URL`, `CORS_ORIGINS`, `MAX_UPLOAD_MB`, `TEMP_VIDEO_DIR`,
`ALLOW_ANONYMOUS_DEMO`, `ENABLE_ML_TRAINING`, `MAX_FRAME_BYTES`,
`MAX_FRAME_DIMENSION`, `MAX_WS_SESSION_SECONDS`, `MAX_WS_FRAMES`,
`MAX_WS_CONNECTIONS`, `GROQ_API_KEY`, `GEMINI_API_KEY`, `PORT`.
See `.env.example`. Never commit real values.

## Supabase SQL order (SQL Editor, idempotent)

1. `supabase_schema.sql`
2. `supabase_recommendation_migration.sql`
3. `supabase_v2_rec_cv_migration.sql`
4. `supabase_v3_security_profile_migration.sql` (onboarding flag, `user_uuid`
   ownership columns, verified video URLs, own-row RLS; rollback notes inside)

`supabase_fix_rls.sql` is the older email-linked RLS script; v3 supersedes it
for the tables it covers — do not run fix_rls after v3.

## Deploy (free, no card)

The image is single-worker with lazy model loading (MediaPipe/ML/chatbot load
on first use), frame downscaling to `MAX_FRAME_DIMENSION`, frame/session caps,
and latest-frame dropping on the WebSocket, to fit 512 MB free tiers.

- **Render Free**: `render.yaml` (Docker, `/health`). 512 MB / 0.1 CPU, sleeps
  after 15 min idle — wake `/health` ~5 min before the defense. If Render asks
  for a card, stop; do not enter one.
- **Railway**: `railway.toml` (Docker). Only if the existing Free plan has room
  without hurting other projects; 512 MB cap, sleeps when idle.
- **Laptop + Cloudflare Quick Tunnel** (strongest defense-day performance):
  run uvicorn locally, then `cloudflared tunnel --url http://localhost:8000`
  and put the printed `https://*.trycloudflare.com` URL in the app's server
  settings. The URL changes every tunnel restart.
- Docker: `docker build -t smart-fitness-backend . && docker run --rm -p 8000:8000 --env-file .env smart-fitness-backend`

Set the env vars above in the platform dashboard (values entered by the owner
only). After deploy, verify `/health`, `/ready`, `/api/v1/live/info`, and one
WebSocket session from the phone on its own network.

## 16 exercise videos (oEmbed-verified 2026-12-23, all live & matched)

| Exercise | Video | Title (channel) |
|---|---|---|
| bicep_curl | MKWBV29S6c0 | PERFECT Bicep Curl Form Tips (DeltaBolic) |
| hammer_curl | Hy5L3-QJETc | How to PROPERLY Dumbbell Hammer Curl (Colossus Fitness) |
| squat | 8uoaYwS6iFM | Squat (Bodyweight) (IU Health) |
| wall_sit | cWTZ8Am1Ee0 | How to Do a Wall Sit Exercise (Medbridge) |
| lunge | HIM0GrawvAU | Dumbbell Static Lunge (Elephant Jay) |
| glute_bridge | LORVjN2bg5o | Glute Bridge Form (Claire DeFitt) |
| push_up | pKZ-lkKKMws | The Only Push Up Guide You Will Ever Need (Stozfit) |
| chest_fly | rk8YayRoTRQ | FIX THESE Dumbbell Chest Fly Mistakes! (DeltaBolic) |
| superman | nuKDHrBlpFs | How to PROPERLY Perform Supermans (Colossus Fitness) |
| bent_over_row | 6gvmcqr226U | How To Do A Dumbbell Bent Over Row (PureGym) |
| shoulder_press | k6tzKisR3NY | The PERFECT Dumbbell Shoulder Press (DeltaBolic) |
| lateral_raise | Kl3LEzQ5Zqs | The Perfect Lateral Raise (DeltaBolic) |
| dips | 4ua3MzaU0QU | The PERFECT Bench Dip! (DeltaBolic) |
| overhead_tricep | b_r_LW4HEcM | The PERFECT Overhead DB Tricep Extension (DeltaBolic) |
| plank | v25dawSzRTM | NEVER Do Planks Like This (Jeremy Ethier) |
| leg_raise | 3oIpxsn6FxQ | Perfect Lying Leg Raises Form (Mobility Doc) |

No replacements were needed. Unknown exercises return `video_url: null`
instead of a misleading squat fallback. Code (`exercise_videos.py`), SQL
(v2 seed + v3 force-update) and `exercice_data/home_exercises_database.csv`
(`video_url` column) carry the same URLs.

## Forma AI flow (backend support)

User data/onboarding -> choose Home or Gym. Home: Vision runs live with the
user (16 exercises, voice-coach cues, post-set mistake report) and the session
persists reps/hold, form score and mistakes. Gym: the generated workout
schedule/table is followed, then completion/RPE/feedback is recorded. The ML
model produces a simple post-exercise report and next-session adaptation, and
generates the workout schedule + nutrition plan. The bilingual chatbot helps
throughout with the user's profile context. Safety/injury filtering, feedback
adaptation and food swaps are preserved.

- `POST /api/v1/rec/workout-report` — persist a Home or Gym report
  (workout + log + saved report; Gym feedback and optional ML prediction
  included) and return summary + next-session step.
- `GET /api/v1/rec/workout-history` — signed-in user's merged history
  (workouts, Home Vision pose analyses, Gym feedback, saved reports).

## Verified claims (checked 2026-12-23)

- Gym catalog 135 exercises (81 upper + 54 lower CSV rows), 42 gym splits,
  14 warm-ups; Home 16 exercises, 20 home splits; 100 foods. Total catalog
  entries 165 (135 + 14 + 16) mapped to 54 YouTube video families
  (16 core + 38 family ids in `exercise_videos.py`).
- Vision tracking is Home-only (the 16); Gym mode is schedule/plan only.
  There is no Store feature/endpoints in the backend.
- RandomForest metadata: accuracy 0.9603 on the synthetic holdout
  (25,000 rows, 596 users, 46 features, scikit-learn 1.9.1) — synthetic-data
  metric, not real-user accuracy.
- SQL defines 20 unique tables with RLS (schema 17 + recommendation 3).
- CV FPS/accuracy figures from slides were not reproduced from a labeled
  dataset in this repo; treat them as presentation claims, not verified here.

## Tests

```bash
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest tests/ -q   # supabase_integration needs real env
```
