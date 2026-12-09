# Smart Fitness — Graduation Project Thesis Documentation (Backend & Cloud Data Engineering)

> **Thesis Merge & Template Alignment Note (Menoufia National University — Faculty of Computers and Artificial Intelligence)**  
> This document delivers the complete, publication-ready **Backend & Supabase Cloud Data Layer** sections aligned with the official Menoufia National University graduation project thesis template:
> - **Chapter 3: Methodology** (`3.1` – `3.7`)
> - **Chapter 4: System Design and Architecture** (`4.1` System Architecture, `4.2` Database Design, and a reserved placeholder for `4.3` User Interface Design)
> - **Chapter 5: Implementation** (`5.1` Development Environment, `5.2` Key Functionalities, `5.3` Implementation Challenges)
>
> All sections below cover **strictly the Backend API, Orchestration Services, Cloud Database (Supabase PostgreSQL), Row-Level Security (RLS), and Cross-Module Integration Gateways**. Explicit **`[Integration Placeholder]`** blocks are preserved wherever the **Machine Learning (ML)**, **Computer Vision (CV)**, and **Frontend (Flutter)** teammates will insert their own specialized chapters/subsections without overlap or conflict.

---

## Front-Matter Reference Lists (For Thesis Book Merging)

### Proposed List of Figures (Backend & Architecture Portion)

| No. | Figure Title | Chapter |
| :---: | :--- | :---: |
| Fig. 3.1 | Iterative and Incremental Software Development Life Cycle (SDLC) Model | Chapter 3 |
| Fig. 4.1 | Smart Fitness High-Level Multi-Tier Backend & Integration Architecture | Chapter 4 |
| Fig. 4.2 | End-to-End HTTP and WebSocket Request Processing Pipeline | Chapter 4 |
| Fig. 4.3 | Smart Fitness Supabase PostgreSQL Entity-Relationship Diagram (20 Tables) | Chapter 4 |
| Fig. 4.4 | *[Reserved for Frontend Team — Mobile/Web UI Wireframes & Screens]* | Chapter 4 |

### Proposed List of Tables (Backend & Architecture Portion)

| No. | Table Title | Chapter |
| :---: | :--- | :---: |
| Table 3.1 | Methodological Approach and Backend Application in Smart Fitness | Chapter 3 |
| Table 3.2 | Role-Based Functional Requirements Matrix (Backend & Integration Scope) | Chapter 3 |
| Table 3.3 | System Layers, Technologies, and Functional Responsibilities | Chapter 3 |
| Table 3.4 | Backend Automated and Integration Test Suite Coverage Matrix | Chapter 3 |
| Table 3.5 | Classification of Backend System Data and Analytical Applications | Chapter 3 |
| Table 4.1 | PostgreSQL Database Functional Domains and Table Inventory (20 Tables) | Chapter 4 |
| Table 4.2 | Custom PostgreSQL Indexing Strategy and Query Optimization | Chapter 4 |
| Table 4.3 | Relational Foreign Key and Ownership Mapping Summary | Chapter 4 |
| Table 4.4 | Row-Level Security (RLS) Policy Matrix and Role Privilege Model | Chapter 4 |
| Table 5.1 | Smart Fitness Backend Technology Stack and Development Environment | Chapter 5 |
| Table 5.2 | Complete RESTful and WebSocket API Endpoints Reference (38 Endpoints) | Chapter 5 |
| Table 5.3 | Summary of Key Backend Implementation Challenges and Architectural Solutions | Chapter 5 |

### Proposed List of Backend Algorithms & Mechanisms

| No. | Algorithm / Mechanism Title | Description | Chapter |
| :---: | :--- | :--- | :---: |
| Alg. 1 | Schema-Aware Multi-Tier Persistence Fallback | Inspects PostgREST `PGRST204` / schema-cache errors on `pose_analysis`, `generated_plans`, `profiles`, and `workout_feedback` and gracefully degrades across `extended_v2` → `extended_v1` → `base` payloads without losing core session data. | Chapter 5 |
| Alg. 2 | Dual-Key RLS Identity Bridging (`current_app_user_id()`) | PostgreSQL `SECURITY DEFINER` function mapping `auth.jwt() ->> 'email'` to legacy integer `public.users.id`, allowing unified Row-Level Security enforcement across both UUID-owned and integer-owned tables. | Chapter 4 & 5 |
| Alg. 3 | Chunked Asynchronous Video Ingestion & Cleanup | Validates video MIME extension against an explicit 9-format whitelist, generates collision-free server-side UUID filenames, streams 1 MB chunks up to `MAX_UPLOAD_MB` (100 MB), dispatches `BackgroundTasks`, and guarantees temp-file deletion in `finally`. | Chapter 5 |
| Alg. 4 | Stateful Real-Time WebSocket Session Lifecycle | Decodes base64/binary frames inside `LiveWorkoutSession`, throttles coaching tips at 0.5 s intervals, classifies faulty joints, guards against 0-rep/0-hold ghost writes on disconnect, and emits partial-save diagnostics. | Chapter 5 |
| Alg. 5 | Hybrid Write-Through / Cache-Aside Preference Persistence | `SupabaseFeedbackRepository` synchronizes adaptive workout feedback and `user_preferences` JSONB documents between fast in-memory lookups and persistent Supabase tables with transparent offline fallback. | Chapter 5 |
| Alg. 6 | Three-Tier LLM-to-Deterministic RAG Failover | Evaluates domain guardrails and Arabic regex biometric extraction first, then cascades through Groq (`qwen/qwen3.8-27b`, `allam-2-7b`), Google Gemini (`gemini-2.5-flash`), and a deterministic RAG knowledge engine while persisting turns asynchronously. | Chapter 5 |

---

# Chapter 3: Methodology

This chapter details the research methodology, software engineering lifecycle, requirements specification, architectural design approach, and verification strategy adopted for developing the **Smart Fitness Backend and Cloud Data Layer**. Because Smart Fitness is a multidisciplinary graduation project uniting **Backend & Cloud Engineering**, **Computer Vision (CV)**, **Machine Learning (ML) Recommendation**, and **Cross-Platform Mobile Frontend (Flutter)**, the methodology was explicitly structured to isolate domain responsibilities behind clean RESTful and WebSocket contracts while ensuring cohesive end-to-end integration.

---

## 3.1 Research Design

The research design follows an **applied and developmental software engineering paradigm** structured along three complementary axes: (1) systematic analysis of data fragmentation and architectural bottlenecks in modern fitness applications, (2) engineering of a decoupled, asynchronous, and security-hardened backend orchestration platform backed by cloud PostgreSQL, and (3) empirical verification through automated unit, static SQL security, API, WebSocket, and live database round-trip tests.

The study combines **descriptive** and **developmental** dimensions. The descriptive dimension evaluates existing fitness software limitations—such as synchronous blocking during video processing, hallucination-prone fitness chatbots, lack of bilingual Arabic/English support, and insecure database access controls. The developmental dimension governs the iterative construction of the FastAPI server, Pydantic validation schemas, Supabase relational/JSONB database schema, Row-Level Security (RLS) policies, and standardized integration gateways for the CV and ML engines.

| Methodology Element | Application in Smart Fitness (Backend & Supabase Scope) |
| :--- | :--- |
| **Problem Identification** | Analysis of blocking video-upload latency, disconnected nutrition/workout tracking, inconsistent Gym vs. Home exercise catalogs, and multi-tenant data exposure risks in client-server fitness apps. |
| **Requirements Analysis** | Derivation of functional API contracts across user onboarding, workout logging, live pose streaming, adaptive recommendations, and AI coaching, alongside non-functional security, latency, and reliability criteria. |
| **System & Data Design** | Modular router–service–core backend architecture on FastAPI; 20-table Supabase PostgreSQL schema bridging Supabase Auth UUIDs and legacy integer identities; JSONB telemetry modeling; strict RLS policies. |
| **Iterative Implementation** | Incremental delivery across five engineering iterations: core API/schema, RLS security hardening, real-time WebSocket & background CV pipeline, adaptive ML recommendation API, and unified v2 Home/Gym + RAG integration. |
| **Testing & Verification** | Automated verification via 80 test methods across 7 test suites (`unittest` + FastAPI `TestClient`), covering API contracts, schema-fallback resilience, static SQL/RLS auditing, live Supabase round-trips, and manual WebSocket testing. |
| **Integration Planning** | Standardized `StandardResponse[T]` JSON envelope, OpenAPI/Swagger auto-documentation, CORS hardening, and idempotent SQL migrations enabling independent parallel development by CV, ML, and Frontend teams. |

*Table 3.1 — Methodological Approach and Backend Application in Smart Fitness*

---

## 3.2 Software Development Life Cycle (SDLC) Model

The backend and cloud infrastructure of Smart Fitness were developed using an **Iterative and Incremental Software Development Life Cycle (SDLC)** model. This model was selected over a rigid Waterfall approach because a multi-team graduation project involving Computer Vision, Machine Learning, and Mobile Frontend components undergoes continuous schema and contract evolution as individual AI models mature.

By decomposing backend delivery into five self-contained, testable increments, each subsystem was implemented, hardened, and verified before downstream modules depended on it:

1. **Iteration 1 — Core API Scaffold & Base Relational Schema:** Established the FastAPI application (`app/main.py`), environment-validated configuration (`app/core/config.py`), lazy Supabase client initialization (`app/core/database.py`), standardized response wrapper (`StandardResponse[T]`), authentication/onboarding endpoints (`/api/v1/auth/*`), and the foundational 17-table PostgreSQL schema (`supabase_schema.sql`).
2. **Iteration 2 — Cloud Database Security Hardening (RLS):** Replaced permissive development access with strict Row-Level Security across all 17 base tables (`supabase_fix_rls.sql`), introducing the `current_app_user_id()` identity-bridging function and restricting anonymous reads strictly to reference catalogs.
3. **Iteration 3 — Asynchronous CV & Real-Time WebSocket Pipeline:** Built non-blocking chunked video upload with `BackgroundTasks` (`app/routers/workouts.py`, `app/services/cv_module.py`), stateful WebSocket frame streaming (`LiveWorkoutSession` in `app/routers/live_cv.py`), and schema-aware landmark/telemetry persistence (`app/services/persistence.py`).
4. **Iteration 4 — Adaptive ML Recommendation Gateway & Hybrid Persistence:** Integrated the recommendation API router (`/api/v1/rec/*`), engineered `SupabaseFeedbackRepository` to pair low-latency in-memory state with durable Supabase persistence, and added `user_preferences`, `workout_feedback`, and `set_progression_logs` via `supabase_recommendation_migration.sql`.
5. **Iteration 5 — Unified v2 Integration & Multilingual RAG Orchestration:** Deployed `supabase_v2_rec_cv_migration.sql` to unify the 16-exercise bilingual CV/Home catalog (`home_exercise_id` `1001`–`1016`), enforce Home vs. Gym location isolation (`training_location`, `training_days`), persist Vision v4.5 telemetry (`hold_seconds`, bilateral angles, mistakes, `coach_summary`), and orchestrate the 3-tier Groq/Gemini/RAG chatbot backend (`/api/v1/ai/chat`).

```mermaid
flowchart LR
    Start["Initial Requirements & Team Contracts"] --> Plan["Planning & Schema Design"]
    Plan --> Design["API & Supabase RLS Design"]
    Design --> Impl["Backend Implementation (FastAPI + SQL)"]
    Impl --> Test["Unit, RLS & Integration Testing"]
    Test --> Eval["Cross-Team Contract Evaluation"]
    Eval -->|"Next Increment (v1 -> RLS -> Live CV -> Rec -> v2)"| Plan
    Eval -->|"All 5 Iterations Verified"| Deploy["Integration-Ready Backend Deployment"]
```

*Figure 3.1 — Iterative and Incremental Software Development Life Cycle (SDLC) Model*

---

## 3.3 Requirements Analysis

### 3.3.1 Functional Requirements

Functional requirements were specified around system actors and architectural boundaries to ensure the backend fulfills all client-facing workflows while providing clean execution entry points for the companion AI subsystems.

| Actor / Subsystem | Core Functional Requirements (Backend & Cloud Data Scope) |
| :--- | :--- |
| **End User / Athlete** *(via Mobile/Web Client)* | Register via Supabase Auth (`/api/v1/auth/signup`); submit biometric onboarding with Gym/Home validation and retrieve persisted profile (`/api/v1/auth/onboarding`, `/profile/{profile_id}`); upload workout videos or stream live camera frames over WebSocket; log manual workouts and retrieve history; request personalized workout/nutrition plans; submit exercise feedback and live intra-set strain logs; request food replacements; converse with the bilingual AI coach and review chat history. |
| **Backend API Gateway & Orchestration Layer** | Validate all inbound payloads via Pydantic v2 schemas; wrap responses in `StandardResponse[T]`; stream video uploads in 1 MB chunks up to 100 MB with server-side UUID filenames and `BackgroundTasks` offloading; manage stateful `LiveWorkoutSession` WebSocket connections; expose unified `/api/v1/rec/*` endpoints for plans, feedback, ML progression, and food replacement; orchestrate 3-tier LLM/RAG chatbot failover with 20-turn session memory. |
| **Supabase Cloud Data & Auth Layer** | Manage user credentials and JWT issuance via Supabase Auth; persist user profiles, workouts, pose telemetry, adaptive preferences, generated plans, and AI chat logs across 20 PostgreSQL tables; enforce strict row-level ownership isolation via RLS; provide read-only public access to reference catalogs (`exercises`, `foods`, `medical_conditions`). |
| **Computer Vision (CV) Engine** *(Cross-Team Boundary)* | Invoked headlessly by `cv_module.py` for asynchronous video processing and frame-by-frame by `LiveWorkoutSession` for real-time tracking. *(Internal pose estimation algorithms are documented by the CV Team.)* |
| **ML & Recommendation Engine** *(Cross-Team Boundary)* | Invoked via `recommendation.py` to compute BMR/TDEE, generate Home/Gym splits, adapt plans from feedback, predict ML progression, and calculate food substitutions. *(Internal ML training and algorithms are documented by the ML Team.)* |

*Table 3.2 — Role-Based Functional Requirements Matrix (Backend & Integration Scope)*

### 3.3.2 Non-Functional Requirements

The backend architecture enforces six core non-functional quality attributes:

- **Security:** Client-facing database access is strictly governed by PostgreSQL Row-Level Security (`ALTER TABLE ... ENABLE ROW LEVEL SECURITY`) on all 20 tables. Backend writes use the configured server key (`SUPABASE_KEY`), while uploaded video filenames are generated server-side via `uuid.uuid4().hex` after stripping client paths (`os.path.basename`) and checking an explicit 9-extension whitelist (`ALLOWED_VIDEO_EXTENSIONS`), mitigating path traversal and arbitrary file upload vulnerabilities. CORS middleware prevents invalid wildcard-plus-credential configurations (`allow_credentials=origins != ["*"]`).
- **Performance & Non-Blocking Concurrency:** Built on ASGI (FastAPI + Uvicorn), heavy video CV analysis is offloaded to `BackgroundTasks` so HTTP `POST /api/v1/workouts/analyze-video` returns immediately. Uploads stream in `1024 * 1024` byte chunks to avoid memory spikes. Twelve targeted B-tree and partial unique indexes optimize high-frequency Supabase queries (such as `pose_analysis`, `workout_feedback`, and `generated_plans`).
- **Reliability & Graceful Degradation:** Database persistence implements schema-aware fallback (`_is_missing_column()` catching PostgREST `PGRST204` and schema-cache errors) so newer code never crashes against older database deployments. Adaptive feedback uses a hybrid memory-plus-Supabase repository (`SupabaseFeedbackRepository`), and the AI assistant cascades cleanly across Groq → Gemini → Deterministic RAG without throwing unhandled exceptions on API outages.
- **Bilingual Support (Arabic & English):** The backend propagates `lang` (`"ar"` / `"en"`) across video analysis, WebSocket coaching tips (`coaching_tip_ar`, `coaching_tip_en`), the 16-exercise Supabase catalog (`name_ar`, `muscle_ar`), and the Arabic-first/English-capable chatbot engine.
- **Maintainability & Modularity:** Code is strictly separated into `app/core/` (configuration & DB), `app/models/` (shared schemas), `app/routers/` (HTTP/WS controllers), `app/services/` (persistence & headless CV orchestration), `app/recommendation/` (adaptive domain logic & API), and `app/chatbot/` (conversational engine). Database evolution is managed through four idempotent (`IF NOT EXISTS`) SQL migration files.
- **Scalability & Deployability:** Stateless HTTP endpoints allow horizontal scaling behind a reverse proxy, while `.env`-driven `pydantic-settings` configuration supports seamless promotion across local development and cloud hosting environments.

---

## 3.4 System Design (Methodological Overview)

### 3.4.1 Architectural Design

Smart Fitness follows a **modular, service-oriented monolithic FastAPI architecture** serving as the central API gateway and orchestration hub. Rather than forcing the mobile frontend to coordinate directly with separate AI scripts, raw database tables, and external LLM providers, the backend exposes a unified `/api/v1/*` surface (plus `/health` and `/`) over HTTP/REST and WebSockets, communicating with Supabase Cloud (PostgreSQL + Auth) as the single source of persistent truth.

### 3.4.2 Module Design

The backend codebase is organized into distinct functional modules under `app/`:
- **`app/core/`**: Environment settings (`config.py`) and lazy Supabase client singleton (`database.py`).
- **`app/models/`**: Shared Pydantic v2 data contracts (`StandardResponse[T]`, `UserProfileOnboarding`, `PhysicalDataInput`, `PlanResponse`, `WorkoutLog`).
- **`app/routers/`**: Six domain routers mounted with versioned prefixes—`auth` (`/api/v1/auth`), `workouts` (`/api/v1/workouts`), `live_cv` (`/api/v1/live`), `nutrition` (`/api/v1/nutrition`), `ai_assistant` (`/api/v1/ai`), and `recommendation` (`/api/v1/rec`).
- **`app/services/`**: Core backend execution services including `persistence.py` (schema-aware Supabase CRUD), `cv_module.py` (headless background video analysis), and `ai_engine.py` (baseline BMR/TDEE planner).
- **`app/recommendation/` & `app/chatbot/`**: Domain-specific orchestration layers wired into the FastAPI routers (`SupabaseFeedbackRepository`, `ChatbotEngine`).

### 3.4.3 Database Design

The relational and semi-structured persistence layer resides on **Supabase (PostgreSQL)** and comprises **20 tables** across **5 functional domains**. Key design methodologies include:
- **Dual Identity Bridging:** Supporting modern Supabase Auth UUIDs (`auth.users.id` → `public.profiles.id`) alongside legacy integer keys (`public.users.id`) via `current_app_user_id()`.
- **Hybrid Relational + JSONB Storage:** Using strict relational columns and foreign keys for queryable identifiers/metrics, paired with `JSONB` columns for variable-length pose landmarks, bilateral joint angles, coaching summaries, adaptive preferences, and generated plans.
- **Domain Constraints:** Database-level `CHECK` constraints (`training_location IN ('gym', 'home')`, `training_days BETWEEN 2 AND 6`) mirroring Pydantic application validation.

### 3.4.4 User Interface Design

> **[Integration Placeholder — To be completed by the Frontend Team]**  
> User interface wireframes, Flutter widget architecture, state management, and screen-by-screen UX flows are documented by the Frontend team. From the backend methodology perspective, UI integration relies strictly on the standardized `StandardResponse[T]` JSON contract (`{success, data, error, message}`), WebSocket real-time coordinate payloads (`landmarks`, `connections`, `x_px`, `y_px`), and auto-generated OpenAPI/Swagger specifications (`/docs`).

### 3.4.5 Technology Stack Selection

| Architecture Layer | Selected Technology (Verified Version) | Methodological Justification |
| :--- | :--- | :--- |
| **Backend Runtime** | Python `3.14.6` | Unified ecosystem compatibility with FastAPI, scientific computing, CV, and ML libraries. |
| **API & ASGI Framework** | FastAPI `0.139.2` + Uvicorn `0.51.0` | Native async I/O, automatic OpenAPI schema generation, and built-in WebSocket support. |
| **Validation & Config** | Pydantic `2.13.4` + `pydantic-settings 2.14.2` | Strict type enforcement, cross-field `@model_validator` rules, and `.env` validation. |
| **Cloud Database & Auth** | Supabase (`supabase-py 2.31.0`, PostgreSQL) | Managed PostgreSQL with `JSONB`, JWT Auth, PostgREST API, and Row-Level Security (RLS). |
| **Real-Time & Uploads** | `websockets 15.0.1`, `python-multipart 0.0.32` | Bidirectional live frame streaming and chunked multipart video/image ingestion. |
| **LLM Orchestration** | `groq 1.7.0`, `google-genai 3.5.0`, `httpx 0.28.1` | Low-latency cloud inference with automatic secondary LLM and local RAG fallback. |
| **Companion CV / ML Runtimes** *(Boundary)* | `mediapipe 1.1.0`, `opencv-python 5.0.0.93`, `scikit-learn 1.9.1` | Co-located in the Python runtime so backend routers invoke CV and ML pipelines in-process without extra IPC overhead. |

*Table 3.3 — System Layers, Technologies, and Functional Responsibilities*

---

## 3.5 Implementation Details (Methodological Overview)

### 3.5.1 Programming Languages
The backend is written in **Python 3.14** utilizing `from __future__ import annotations`, generic typing (`Generic[T]`, `TypeVar`), async route handlers, and context-safe resource management (`try...finally`). Database schemas, migrations, functions, and security policies are authored in **PostgreSQL SQL and PL/pgSQL**, using transactional `DO $$ ... END $$;` blocks for idempotency.

### 3.5.2 Frameworks & Libraries
- **FastAPI & Starlette:** Route modularization (`APIRouter`), CORS middleware, `BackgroundTasks`, `UploadFile` streaming, and `WebSocket` lifecycle management.
- **Pydantic v2:** Request/response serialization, numeric bounds (`ge`, `le`, `gt`), and cross-field validation (`validate_training_days_for_location`).
- **Supabase Python SDK:** PostgREST table queries (`.table(...).select/insert/upsert/delete`) and Supabase Auth integration (`auth.sign_up`).
- **Groq & Google GenAI SDKs:** Cloud LLM clients initialized defensively on startup with explicit timeouts (`timeout=6.0`, `max_retries=1` for Groq).

### 3.5.3 Tools & DevOps
Development is standardized through an isolated Python virtual environment (`venv`), pinned dependency manifests (`requirements.txt`), environment-variable configuration via `python-dotenv 1.2.2` (`.env`), OpenAPI interactive documentation (`/docs`), idempotent SQL migration scripts executed in the Supabase SQL Editor, and a dedicated WebSocket verification client (`ws_test_client.py`).

### 3.5.4 Specific Backend Engineering Techniques
1. **Standardized API Envelope (`StandardResponse[T]`):** Guarantees uniform client parsing across success, validation error, partial persistence, and upstream outage states.
2. **Schema-Aware Multi-Tier Fallback (`persistence.py`):** Catches PostgREST `PGRST204` / missing-column errors and retries with backward-compatible payload subsets while returning an explicit `warning` string.
3. **Dual-Key RLS Identity Bridging:** Uses `SECURITY DEFINER` SQL function `current_app_user_id()` to resolve JWT email claims to legacy integer IDs without disabling RLS.
4. **Hybrid Memory/Supabase Repository (`SupabaseFeedbackRepository`):** Combines an `InMemoryFeedbackRepository` cache with write-through Supabase persistence and automatic fallback on network/config issues.
5. **Deterministic Thread-Pinning (`app/main.py`):** Sets `OPENBLAS_NUM_THREADS=1`, `OMP_NUM_THREADS=1`, and `MKL_NUM_THREADS=1` prior to NumPy/CV imports to prevent Windows native thread contention.

---

## 3.6 Testing Strategy

To ensure backend correctness, database security, and integration reliability across all modules, a multi-layered testing strategy was executed using Python's `unittest` framework and FastAPI's `TestClient`, totaling **80 automated test methods across 7 test suites**, supplemented by a manual end-to-end WebSocket client.

- **Unit & Persistence Logic Testing (`test_persistence.py`, `test_v2_updates.py`):** Tests payload construction, schema-fallback behavior (`extended_v2` → `extended_v1` → `base`), rejection of non-schema database errors without silent downgrade, automatic `exercise_id` resolution, profile UUID validation, and Home vs. Gym catalog/split isolation.
- **Static SQL & RLS Security Auditing (`test_rls_sql.py`):** Programmatically parses `supabase_schema.sql` and `supabase_fix_rls.sql` to guarantee that RLS is enabled on all 17 base tables, `DISABLE ROW LEVEL SECURITY` never appears, `GRANT ALL` and `TO ANON USING` are absent, public `USING (true)` policies are restricted strictly to the 3 reference tables, `SERVICE_ROLE` secrets never leak into client policies, and all DDL statements are idempotent.
- **API & WebSocket Integration Testing (`test_api_endpoints.py`, `test_live_api.py`):** Exercises HTTP routes with mocked persistence (`unittest.mock.patch`) to verify honest reporting of partial saves and failures, file-extension/exercise validation before disk writes, `/analyze-frame` image decoding and optional overlay rendering, and WebSocket `text`/`binary` frame streaming, invalid exercise closure (`code=1008`), malformed frame recovery, and zero-rep disconnect guards.
- **Live Cloud Round-Trip Testing (`test_supabase_integration.py`):** Conditionally executes real read/write/delete round-trips against a configured Supabase instance across `workouts`, `workout_logs`, `pose_analysis`, `generated_plans`, `nutrition_plans`, `ai_interactions`, and `profiles`, cleaning up all test rows and temporary auth users in `tearDown`.
- **Manual End-to-End WebSocket Verification (`ws_test_client.py`):** Streams live webcam or video frames via `websockets` to `/api/v1/live/ws/track/{exercise_name}`, rendering server-returned landmarks, connections, reps, and Arabic/English coaching cues.

| Test Suite File | Test Count | Testing Level | Primary Verification Scope |
| :--- | :---: | :--- | :--- |
| `tests/test_api_endpoints.py` | 16 | API Integration (Mocked DB) | `/health`, route registration, plan persistence IDs, partial-save reporting, upload validation, chat & onboarding contracts |
| `tests/test_cv_engine.py` | 15 | CV Integration / Unit *(Boundary)* | 33 landmarks, connection validity, coordinate serialization, blank-frame safety, rep state machine *(CV Team domain)* |
| `tests/test_live_api.py` | 12 | Live HTTP & WebSocket Integration | `/analyze-frame`, optional JPEG overlay, WS text/binary frames, error recovery, 0-rep ghost-record prevention |
| `tests/test_persistence.py` | 10 | Unit (Persistence Layer) | Multi-tier `PGRST204` fallback, non-schema error propagation, `exercise_id` lookup, authenticated UUID enforcement |
| `tests/test_rls_sql.py` | 10 | Static Security & DDL Audit | RLS enabled everywhere, ownership predicates, 3-table public read limit, no `GRANT ALL`, idempotency |
| `tests/test_supabase_integration.py` | 7 | Live Cloud E2E Integration | Real Supabase round-trips across 7 tables + auth cleanup (skips gracefully if `.env` lacks Supabase keys) |
| `tests/test_v2_updates.py` | 10 | Unified v2 System Integration | 16-exercise catalog, Home vs. Gym 2–6 day rules, RAG isolation, v2 SQL idempotency & RLS |

*Table 3.4 — Backend Automated and Integration Test Suite Coverage Matrix (Total: 80 Test Methods)*

### 3.6.1 Testing Gaps & Recommendations
While core backend endpoints, persistence fallbacks, and SQL RLS policies are thoroughly tested, three areas remain recommended for future hardening: (1) adding end-to-end **JWT authentication middleware tests** once FastAPI routes enforce bearer-token extraction directly rather than relying on client-supplied `user_id` parameters, (2) executing **automated concurrency and load benchmarks** on `/api/v1/live/ws/track/{exercise_name}` under 20+ simultaneous camera streams, and (3) configuring a **CI/CD pipeline** (e.g., GitHub Actions) to run all non-live tests automatically on every pull request.

---

## 3.7 Data Collection and Analysis (Backend Data Pipeline & Schema Perspective)

> **[Integration Placeholder — Datasets Curated by ML & CV Teams]**  
> The construction of the synthetic progression training dataset (`data/synthetic_training_data.csv`), feature importance analysis, reference exercise pose trajectories (`app/services/references/*.npy`), and raw nutrition/exercise CSV databases (`exercice_data/`, `nutration_data/`) are documented by the **Machine Learning** and **Computer Vision** teams. This section focuses strictly on how the **Backend and Supabase Data Layer** ingests, validates, structures, and persists operational user data.

### 3.7.1 Backend Data Ingestion & Structuring Pipeline
Operational data enters the backend through four validated pipelines:
1. **Biometric & Profile Pipeline (`/api/v1/auth/onboarding`):** Collects age, sex, weight, height, activity level, fitness goal, medical conditions, `training_location`, and `training_days`, validates bounds via `UserProfileOnboarding`, computes deterministic BMR/TDEE/BMI, and upserts to `public.profiles`.
2. **Real-Time & Video Pose Telemetry Pipeline (`/api/v1/live/*`, `/api/v1/workouts/analyze-video`):** Captures session-level metrics (`reps`, `hold_seconds`, `form_score`, `orientation`, `active_side`, `duration_seconds`) alongside semi-structured `JSONB` payloads (`landmarks`, `connections`, `angles`, `left_angles`, `right_angles`, `evaluations`, `mistakes`, `coach_summary`) in `public.pose_analysis`.
3. **Adaptive Feedback & Intra-Set Auto-Regulation Pipeline (`/api/v1/rec/feedback/workout`, `/api/v1/rec/workout/set-progression`):** Captures post-exercise RPE, difficulty, completion, like/dislike, and pain flags into `public.workout_feedback`, aggregates learned affinities into `public.user_preferences` (`JSONB`), and records live per-set strain decisions into `public.set_progression_logs`.
4. **Plans & Conversational Audit Pipeline (`/api/v1/rec/recommend`, `/api/v1/nutrition/generate-plan`, `/api/v1/ai/chat`):** Persists versioned full workout/nutrition plans in `public.generated_plans` (`JSONB`) and `public.nutrition_plans`, and logs every chatbot query, engine tag (`groq_llm_rag`, `gemini_llm_rag`, `deterministic_rag_agent`, `guardrail_safety`), and response into `public.ai_interactions`.

| Data Category | Representative Backend / Supabase Fields | Analytical & Operational Application |
| :--- | :--- | :--- |
| **User Biometrics & Profiles** | `id` (UUID), `age`, `weight_kg`, `height_cm`, `bmr`, `bmi`, `daily_calories`, `training_location`, `training_days` | Caloric target computation, Home vs. Gym split eligibility, longitudinal body-weight tracking (`weight_logs`). |
| **Workouts & Exercise Logs** | `workout_logs.exercise_id`, `sets_done`, `reps_done`, `notes`, `workouts.duration_minutes`, `date` | Adherence tracking, training volume aggregation, and linking live CV sessions to structured workout logs. |
| **Pose Telemetry (CV)** | `session_id`, `source`, `exercise_name`, `reps`, `hold_seconds`, `form_score`, `left_angles`, `right_angles`, `mistakes`, `coach_summary` | Form quality trending, bilateral asymmetry diagnostics, recurring mistake frequency analysis, and skeleton replay. |
| **Adaptive Feedback & Sets** | `workout_feedback` (`rpe`, `difficulty`, `pain`, `liked`), `user_preferences` (`blocked_exercises`, `preferred_equipment`), `set_progression_logs` (`target_rir`) | Automated safety blocking on pain reports, equipment affinity weighting, and intra-workout load/rep calibration. |
| **Plans & AI Interactions** | `generated_plans` (`plan_type`, `model_used`, `response_json`, `version`), `ai_interactions` (`question`, `response`, `type`) | Plan version auditing, fallback engine observability (`groq` vs. `gemini` vs. `rag`), and user coaching history retrieval. |

*Table 3.5 — Classification of Backend System Data and Analytical Applications*

### 3.7.2 Representative Backend Payload Examples

**Standardized API Envelope (`StandardResponse[T]`):**
```json
{
  "success": true,
  "data": {
    "profile_id": "550e8400-e29b-41d4-a716-446655440000",
    "bmr": 1780.0,
    "tdee": 2759.0,
    "bmi": 24.69,
    "training_location": "home",
    "training_days": 6,
    "persisted": true
  },
  "error": null,
  "message": "Onboarding complete and saved to Supabase."
}
```

**Persisted Pose Telemetry Snapshot (`public.pose_analysis`):**
```json
{
  "session_id": "9f1c2e7a-3b4d-4c8e-9a11-7b8e12345678",
  "exercise_name": "lateral_raise",
  "source": "live_camera",
  "orientation": "front",
  "active_side": "both",
  "reps": 10,
  "hold_seconds": 0.0,
  "form_score": 91.4,
  "left_angles": { "shoulder_abduction": 87.5 },
  "right_angles": { "shoulder_abduction": 86.2 },
  "mistakes": { "lateral_wrists_high": 2 },
  "lang": "ar"
}
```

---

# Chapter 4: System Design and Architecture

This chapter presents the detailed architectural and database design of the **Smart Fitness Backend and Supabase Cloud Infrastructure**. It defines the multi-tier system architecture, internal request processing lifecycle, cross-team integration contracts, the complete 20-table relational/JSONB database schema, indexing strategy, and Row-Level Security (RLS) model.

---

## 4.1 System Architecture

Smart Fitness implements a **decoupled multi-tier client–server architecture** centered on a modular **FastAPI** application that acts as the unified backend gateway and orchestration engine.

- **Tier 1 — Client / Presentation Layer:** Consists of the cross-platform **Flutter** mobile application (and test/Swagger clients). Clients authenticate directly via Supabase Auth or `/api/v1/auth/signup` and communicate with the backend over HTTPS (REST JSON / multipart upload) and WebSockets (`ws://` / `wss://`). *(UI implementation is detailed by the Frontend Team.)*
- **Tier 2 — Application & Orchestration Layer (FastAPI / Uvicorn):** Runs as an asynchronous ASGI Python service (`app/main.py`) configured with `CORSMiddleware` and six domain `APIRouter` modules exposing **38 endpoints** (37 HTTP + 1 WebSocket). It handles Pydantic input validation, chunked video streaming, `BackgroundTasks` scheduling, stateful `LiveWorkoutSession` management via `ConnectionManager`, and invokes the co-located Computer Vision, ML Recommendation, and RAG/Chatbot engines.
- **Tier 3 — Data & Identity Layer (Supabase Cloud):** Backed by **Supabase Managed PostgreSQL** (`supabase-py` client) and **Supabase Auth**. Stores relational records and semi-structured `JSONB` telemetry across **20 tables** protected by strict Row-Level Security (RLS). The backend connects using the privileged server key (`SUPABASE_KEY`) via `get_supabase_client()`, while direct client queries remain isolated by JWT `auth.uid()` policies.
- **Tier 4 — External AI Cloud Providers:** The chatbot subsystem integrates with **Groq Cloud** (`qwen/qwen3.8-27b`, `allam-2-7b`) and **Google Gemini** (`gemini-2.5-flash`) for Arabic/English RAG-grounded coaching, automatically falling back to the local deterministic RAG engine if external APIs are unavailable or unconfigured.

```mermaid
flowchart TD
    subgraph T1["Tier 1 — Presentation Layer (Frontend Team)"]
        Flutter["Flutter Mobile App & Swagger / WS Clients"]
    end

    subgraph T2["Tier 2 — FastAPI Application & Orchestration Layer"]
        MW["CORSMiddleware & Uvicorn ASGI Server"]
        R_Auth["auth Router (/api/v1/auth)"]
        R_Work["workouts Router (/api/v1/workouts)"]
        R_Live["live_cv Router (/api/v1/live + WS)"]
        R_Nut["nutrition Router (/api/v1/nutrition)"]
        R_Rec["recommendation Router (/api/v1/rec)"]
        R_AI["ai_assistant Router (/api/v1/ai)"]
        Persist["Schema-Aware Persistence Service (persistence.py)"]
        BG["FastAPI BackgroundTasks (cv_module.py)"]
        CV_Bound["CV Engine Boundary (PoseAnalyzer)"]
        ML_Bound["ML & Adaptive Rec Boundary (RecommendationSystem)"]
        Bot_Bound["Chatbot Engine (3-Tier LLM + RAG)"]
    end

    subgraph T3["Tier 3 — Supabase Cloud Data & Auth Layer"]
        SupaAuth["Supabase Auth (JWT Users)"]
        SupaDB["Supabase PostgreSQL (20 Tables + JSONB + RLS)"]
    end

    subgraph T4["Tier 4 — External LLM Providers"]
        Groq["Groq API (Qwen / Allam)"]
        Gemini["Google Gemini API (gemini-2.5-flash)"]
    end

    Flutter -->|"HTTPS REST / Multipart / WebSocket"| MW
    Flutter -.->|"Direct Auth SDK"| SupaAuth
    MW --> R_Auth & R_Work & R_Live & R_Nut & R_Rec & R_AI
    R_Auth --> SupaAuth
    R_Auth & R_Nut --> Persist
    R_Work --> BG --> CV_Bound --> Persist
    R_Live --> CV_Bound --> Persist
    R_Rec --> ML_Bound --> Persist
    R_AI --> Bot_Bound --> Persist
    Bot_Bound --> Groq & Gemini
    Persist -->|"Server Key (PostgREST)"| SupaDB
```

*Figure 4.1 — Smart Fitness High-Level Multi-Tier Backend & Integration Architecture*

### Request Lifecycle Pipeline

Every incoming HTTP or WebSocket request traverses a predictable execution pipeline, ensuring consistent validation, error handling, and persistence guarantees:

```mermaid
flowchart TD
    A["Client Request (HTTP / Multipart / WebSocket)"] --> B["Uvicorn ASGI Server & CORSMiddleware"]
    B --> C["FastAPI Router Dispatch (/api/v1/*)"]
    C --> D["Pydantic v2 Schema / Query / File Extension Validation"]
    D -->|"Validation Error"| E["HTTP 422 / StandardResponse(success=false)"]
    D -->|"Valid"| F{"Execution Mode"}
    F -->|"Sync REST"| G["Domain Service / ML / RAG / Persistence"]
    F -->|"Video Upload"| H["1 MB Chunked Stream -> UUID Temp File -> BackgroundTasks"]
    F -->|"Live WS"| I["ConnectionManager -> LiveWorkoutSession.process_frame()"]
    G --> J["Supabase PostgREST Write (with PGRST204 Fallback)"]
    H --> K["Immediate HTTP 200 (Analyzing...) -> Async CV -> Finally Cleanup"]
    I --> L["Real-Time JSON Frame Telemetry -> Persist on Disconnect (if reps/hold > 0)"]
    J --> M["StandardResponse[T] JSON Payload"]
```

*Figure 4.2 — End-to-End HTTP and WebSocket Request Processing Pipeline*

### 4.1.1 Integration Contracts with Companion Subsystems

To preserve clear team ownership while enabling seamless system assembly, the backend enforces strict software contracts at each subsystem boundary:

1. **Computer Vision Subsystem Boundary:** The backend does not implement pose-estimation geometry; instead, `app/services/cv_module.py` and `app/routers/live_cv.py` instantiate `PoseAnalyzer(enable_audio=False, lang=...)` headlessly. Server-side audio (`pyttsx3` / `sounddevice`) is explicitly disabled so audio feedback is rendered on the client device using structured `tip_key`, `coaching_tip_ar`, and `coaching_tip_en` fields.
2. **Machine Learning & Recommendation Subsystem Boundary:** `app/routers/recommendation.py` exposes the recommendation team's `RecommendationSystem`, `MLProgressionService`, `IntraSetProgressionEngine`, and `FoodReplacementService` under `/api/v1/rec/*`, injecting `SupabaseFeedbackRepository` as the `FeedbackRepository` implementation so ML and preference state persist directly to Supabase without coupling the core ML logic to SQL.
3. **Frontend Subsystem Boundary:** The Flutter client receives consistent `StandardResponse[T]` payloads across all REST endpoints and standardized landmark/connection coordinates (`x`, `y`, `z`, `visibility`, `x_px`, `y_px`) over WebSocket so skeleton overlays render accurately regardless of client screen aspect ratio.

---

## 4.2 Database Design (Supabase PostgreSQL)

The Smart Fitness database is hosted on **Supabase PostgreSQL** (with the `pgcrypto` extension enabled) and comprises **20 tables** organized into **5 functional domains**.

| Domain | Tables | Architectural Role |
| :--- | :--- | :--- |
| **1. Core Identity & Auth Bridging** | `profiles`, `users` | `profiles` stores UUID-keyed user biometrics, BMR/BMI/calories, `training_location`, and `training_days`, linked via `profiles_id_fkey` to `auth.users(id)`. `users` preserves legacy integer account records mapped via `current_app_user_id()`. |
| **2. Public Reference Catalogs** | `exercises`, `foods`, `medical_conditions` | Read-only reference tables accessible to both `anon` and `authenticated` roles. `exercises` houses the unified 16-exercise bilingual CV/Home catalog (`exercise_key`, `name_ar`, `muscle_ar`, `tracking_type`, `camera_view`, `training_location`, `home_exercise_id` `1001`–`1016`). |
| **3. Workouts & CV Telemetry** | `workouts`, `workout_logs`, `pose_analysis` | Tracks completed workouts (UUID-owned), structured set/rep logs (integer-owned), and detailed CV session telemetry (`pose_analysis`) including Vision v4.5 `hold_seconds`, `left_angles`, `right_angles`, `mistakes`, `coach_summary`, and `lang`. |
| **4. Plans, Adaptive Feedback & AI** | `workout_plans`, `plan_details`, `nutrition_plans`, `generated_plans`, `user_preferences`, `workout_feedback`, `set_progression_logs`, `ai_interactions`, `recommendation_history` | Persists legacy and v2 `JSONB` workout/nutrition plans, learned `user_preferences`, post-workout feedback (`rpe`, `difficulty`, `pain`), live intra-set auto-regulation logs (`target_rir`, `coaching_cue`), and bilingual AI chatbot interactions. |
| **5. Health & Daily Tracking** | `user_medical_history`, `food_logs`, `weight_logs` | Records user medical condition associations, daily meal/calorie intake logs, and longitudinal body-weight check-ins (`UUID`-owned). |

*Table 4.1 — PostgreSQL Database Functional Domains and Table Inventory (20 Tables)*

### Entity-Relationship Diagram

```mermaid
erDiagram
    AUTH_USERS ||--o| PROFILES : "1:1 id (CASCADE)"
    PROFILES ||--o{ WORKOUTS : "user_id (SET NULL)"
    PROFILES ||--o{ GENERATED_PLANS : "user_id (CASCADE)"
    PROFILES ||--o{ WEIGHT_LOGS : "user_id (CASCADE)"
    AUTH_USERS ||--o{ AI_INTERACTIONS : "user_uuid (CASCADE)"

    USERS ||--o{ WORKOUT_LOGS : "user_id (SET NULL)"
    USERS ||--o{ POSE_ANALYSIS : "user_id (SET NULL)"
    USERS ||--o{ WORKOUT_PLANS : "user_id (CASCADE)"
    USERS ||--o{ NUTRITION_PLANS : "user_id (CASCADE)"
    USERS ||--o{ AI_INTERACTIONS : "user_id (CASCADE)"
    USERS ||--o{ RECOMMENDATION_HISTORY : "user_id (CASCADE)"
    USERS ||--o{ USER_MEDICAL_HISTORY : "user_id (CASCADE)"
    USERS ||--o{ FOOD_LOGS : "user_id (CASCADE)"

    EXERCISES ||--o{ WORKOUT_LOGS : "exercise_id (SET NULL)"
    EXERCISES ||--o{ PLAN_DETAILS : "exercise_id (SET NULL)"
    WORKOUT_PLANS ||--o{ PLAN_DETAILS : "plan_id (CASCADE)"
    MEDICAL_CONDITIONS ||--o{ USER_MEDICAL_HISTORY : "condition_id (CASCADE)"

    PROFILES {
        uuid id PK
        text full_name
        int age
        float weight_kg
        float height_cm
        text activity_level
        text goal
        float bmr
        float bmi
        float daily_calories
        text training_location
        int training_days
    }
    USERS {
        bigint id PK
        text name
        text email UK
        int age
        float weight
        float height
        text fitness_level
        text goal
    }
    EXERCISES {
        bigint id PK
        text exercise_key UK
        text name
        text name_ar
        text muscle_group
        text muscle_ar
        text tracking_type
        text camera_view
        text training_location
        int home_exercise_id
    }
    POSE_ANALYSIS {
        bigint id PK
        bigint user_id FK
        uuid session_id
        text exercise_name
        text source
        int reps
        float form_score
        float hold_seconds
        jsonb landmarks
        jsonb connections
        jsonb left_angles
        jsonb right_angles
        jsonb mistakes
        jsonb coach_summary
        text lang
    }
    GENERATED_PLANS {
        uuid id PK
        uuid user_id FK
        text plan_type
        text model_used
        jsonb response_json
        int version
        text training_location
    }
    USER_PREFERENCES {
        uuid id PK
        text user_id UK
        jsonb exercise_preferences
        jsonb preferred_equipment
        jsonb blocked_exercises
    }
    WORKOUT_FEEDBACK {
        bigint id PK
        text user_id
        int exercise_id
        text training_location
        float rpe
        text difficulty
        bool pain
        bool liked
    }
    SET_PROGRESSION_LOGS {
        bigint id PK
        text user_id
        int exercise_id
        int current_set
        float weight_lifted_kg
        int reps_completed
        bool felt_strain_last_two_reps
        float recommended_weight_kg
        int target_rir
    }
```

*Figure 4.3 — Smart Fitness Supabase PostgreSQL Entity-Relationship Diagram (Core & v2 Schema)*

### Key Database Design Decisions & Constraints

1. **Dual Identity Support:** Newer tables (`profiles`, `workouts`, `generated_plans`, `weight_logs`) use `UUID` keys referencing `auth.users(id)` / `profiles(id)`, while legacy tables (`workout_logs`, `pose_analysis`, `nutrition_plans`, etc.) use `BIGINT` keys referencing `public.users(id)`. Adaptive v2 tables (`user_preferences`, `workout_feedback`, `set_progression_logs`) use `TEXT user_id` to seamlessly accept both UUIDs and string identifiers while still enforcing `(select auth.uid())::text = user_id` in RLS. `ai_interactions` supports both `user_id` (`BIGINT`) and `user_uuid` (`UUID`).
2. **Database-Level Domain Integrity:** `profiles` enforces `CHECK (training_location IN ('gym', 'home'))` and `CHECK (training_days BETWEEN 2 AND 6)`, preventing invalid training configurations even if written outside FastAPI.
3. **JSONB Telemetry & Plan Storage:** Storing `landmarks`, `connections`, `left_angles`, `right_angles`, `mistakes`, and `coach_summary` as `JSONB` in `pose_analysis`, and full structured plans in `generated_plans.response_json`, eliminates excessive EAV joins while preserving PostgreSQL indexing and querying capabilities.
4. **Indexing Strategy (12 Custom Indexes):**

| Index Name | Table | Indexed Columns & Type | Optimization Purpose |
| :--- | :--- | :--- | :--- |
| `idx_pose_analysis_session_id` | `pose_analysis` | `(session_id)` B-tree | Fast lookup by background/WS `analysis_id` |
| `idx_pose_analysis_source_filename` | `pose_analysis` | `(source_filename)` B-tree | Video upload tracking and deduplication |
| `idx_pose_analysis_created_at` | `pose_analysis` | `(created_at DESC)` B-tree | Accelerates `/pose-analysis/latest` and history pagination |
| `idx_pose_analysis_user_exercise` | `pose_analysis` | `(user_id, exercise_name, created_at DESC)` | Composite index for per-user exercise progress curves |
| `idx_exercises_exercise_key` | `exercises` | `(exercise_key)` UNIQUE Partial (`WHERE NOT NULL`) | Enforces unique canonical CV key mapping across 16 exercises |
| `idx_user_preferences_user_id` | `user_preferences` | `(user_id)` UNIQUE B-tree | Guarantees 1 adaptive preference profile per user (`upsert`) |
| `idx_workout_feedback_user_id` | `workout_feedback` | `(user_id)` B-tree | Fast retrieval of user feedback history |
| `idx_workout_feedback_exercise_id` | `workout_feedback` | `(exercise_id)` B-tree | Exercise-level feedback aggregation |
| `idx_workout_feedback_user_location` | `workout_feedback` | `(user_id, training_location, created_at DESC)` | Isolates Home vs. Gym feedback queries cleanly |
| `idx_set_progression_logs_user_id` | `set_progression_logs` | `(user_id)` B-tree | Retrieves intra-workout set calibration history |
| `idx_ai_interactions_user_uuid` | `ai_interactions` | `(user_uuid)` B-tree | Fast UUID-based chatbot history lookup |
| `idx_generated_plans_user_type` | `generated_plans` | `(user_id, plan_type, created_at DESC)` | Fast retrieval of latest Home or Gym recommendation plan |

*Table 4.2 — Custom PostgreSQL Indexing Strategy and Query Optimization*

### Relational Foreign Key Summary

| From Table | To Table | Foreign Key Column | References | On Delete Behavior |
| :--- | :--- | :--- | :--- | :--- |
| `profiles` | `auth.users` | `id` | `id` | `ON DELETE CASCADE` |
| `workouts` | `profiles` | `user_id` | `id` | `ON DELETE SET NULL` |
| `generated_plans` | `profiles` | `user_id` | `id` | `ON DELETE CASCADE` |
| `weight_logs` | `profiles` | `user_id` | `id` | `ON DELETE CASCADE` |
| `workout_logs` | `users` | `user_id` | `id` | `ON DELETE SET NULL` |
| `workout_logs` | `exercises` | `exercise_id` | `id` | `ON DELETE SET NULL` |
| `pose_analysis` | `users` | `user_id` | `id` | `ON DELETE SET NULL` |
| `workout_plans` | `users` | `user_id` | `id` | `ON DELETE CASCADE` |
| `plan_details` | `workout_plans` | `plan_id` | `id` | `ON DELETE CASCADE` |
| `plan_details` | `exercises` | `exercise_id` | `id` | `ON DELETE SET NULL` |
| `nutrition_plans` | `users` | `user_id` | `id` | `ON DELETE CASCADE` |
| `ai_interactions` | `users` | `user_id` | `id` | `ON DELETE CASCADE` |
| `ai_interactions` | `auth.users` | `user_uuid` | `id` | `ON DELETE CASCADE` |
| `recommendation_history` | `users` | `user_id` | `id` | `ON DELETE CASCADE` |
| `user_medical_history` | `users` | `user_id` | `id` | `ON DELETE CASCADE` |
| `user_medical_history` | `medical_conditions` | `condition_id` | `id` | `ON DELETE CASCADE` |
| `food_logs` | `users` | `user_id` | `id` | `ON DELETE CASCADE` |

*Table 4.3 — Relational Foreign Key and Ownership Mapping Summary*

### 4.2.1 Row-Level Security (RLS) & Privilege Matrix

Row-Level Security is **enabled on all 20 tables** (`ALTER TABLE ... ENABLE ROW LEVEL SECURITY`). Prior permissive development policies are programmatically dropped inside `DO $$` loops so only strict least-privilege policies remain active. The FastAPI backend uses the privileged server key (`SUPABASE_KEY`), while `anon` and `authenticated` client SDK sessions are restricted according to five policy tiers:

| Security Tier | Covered Tables | Policy Predicate (`USING` / `WITH CHECK`) | Role Grants |
| :--- | :--- | :--- | :--- |
| **Tier 1: UUID-Owned** | `profiles`, `workouts`, `generated_plans`, `weight_logs` | `auth.uid() = id` (for `profiles`) or `auth.uid() = user_id` | `SELECT, INSERT, UPDATE, DELETE` to `authenticated` |
| **Tier 2: Text-UUID Adaptive** | `user_preferences`, `workout_feedback`, `set_progression_logs` | `(select auth.uid())::text = user_id` *(initPlan-optimized subquery preventing per-row `auth.uid()` re-evaluation)* | `SELECT, INSERT, UPDATE, DELETE` to `authenticated` |
| **Tier 3: Legacy Integer-Owned** | `users`, `workout_logs`, `pose_analysis`, `workout_plans`, `nutrition_plans`, `ai_interactions`, `recommendation_history`, `user_medical_history`, `food_logs` | `user_id = public.current_app_user_id()` (`id = ...` on `users`); `current_app_user_id()` is a `STABLE SECURITY DEFINER` function matching `lower(auth.jwt() ->> 'email')` | `SELECT, INSERT, UPDATE, DELETE` to `authenticated` (`SELECT, UPDATE` only on `users`) |
| **Tier 4: Inherited Parent Ownership** | `plan_details` | `EXISTS (SELECT 1 FROM public.workout_plans wp WHERE wp.id = plan_details.plan_id AND wp.user_id = public.current_app_user_id())` | `SELECT, INSERT, UPDATE, DELETE` to `authenticated` |
| **Tier 5: Public Reference Read-Only** | `exercises`, `foods`, `medical_conditions` | `FOR SELECT USING (true)` (no `INSERT`/`UPDATE`/`DELETE` policies for clients) | `SELECT` only to `anon, authenticated` |

*Table 4.4 — Row-Level Security (RLS) Policy Matrix and Role Privilege Model*

---

## 4.3 User Interface Design

> **[Integration Placeholder — Reserved for the Frontend Team]**  
> This section will be populated by the Frontend team with the Flutter mobile/web UI architecture, screen flow diagrams, component hierarchy, Arabic (RTL) / English (LTR) theming details, and annotated screenshots of the user-facing interfaces (Onboarding, Live AI Camera Skeleton Overlay, Workout/Nutrition Plan Viewer, Food Replacement, and AI Coach Chat).

---

# Chapter 5: Implementation

This chapter documents the concrete implementation of the **Smart Fitness Backend and Supabase Integration Layer**. It details the development environment, core FastAPI modules, persistence and security mechanisms, real-time WebSocket and background video pipelines, recommendation and RAG orchestration endpoints, complete API specifications, and key engineering challenges resolved during development.

---

## 5.1 Development Environment

### 5.1.1 Backend Stack
The backend server is implemented in **Python 3.14.6** using **FastAPI 0.139.2** and served via **Uvicorn 0.51.0** (`uvicorn[standard]`). Request validation, serialization, and environment configuration are handled by **Pydantic 2.13.4** and **pydantic-settings 2.14.2**. Real-time bidirectional frame streaming relies on **websockets 15.0.1**, while video and image uploads are parsed through **python-multipart 0.0.32**.

### 5.1.2 Cloud Database & Authentication Stack
Data persistence and identity management are powered by **Supabase** (`supabase-py 2.31.0`), interfacing with a managed **PostgreSQL** instance via PostgREST and **Supabase Auth**. Database schema evolution, constraints, indexes, and Row-Level Security (RLS) policies are versioned across four idempotent SQL scripts (`supabase_schema.sql`, `supabase_fix_rls.sql`, `supabase_recommendation_migration.sql`, and `supabase_v2_rec_cv_migration.sql`).

### 5.1.3 AI Orchestration & Integration Dependencies
External LLM communication for the fitness coaching assistant utilizes **groq 1.7.0** (primary provider) and **google-genai 3.5.0** (secondary provider), backed by **httpx 0.28.1** and **python-dotenv 1.2.2**. Because the CV (`mediapipe 1.1.0`, `opencv-python 5.0.0.93`, `fastdtw`, `scipy`) and ML (`scikit-learn 1.9.1`, `joblib`, `pandas`, `numpy`) engines execute in-process within the same Python virtual environment, `app/main.py` pins OpenBLAS, OMP, and MKL threads to `1` at process startup before NumPy is imported.

| Component | Technology / Exact Version | Role in Smart Fitness Backend |
| :--- | :--- | :--- |
| **Programming Language** | Python `3.14.6` | Core typed backend implementation with `async`/`await` concurrency |
| **Web / API Framework** | FastAPI `0.139.2` | Modular routing (`APIRouter`), OpenAPI docs, `BackgroundTasks`, WebSockets |
| **ASGI Server** | Uvicorn `0.51.0` | High-performance async HTTP and WebSocket server runtime |
| **Validation & Settings** | Pydantic `2.13.4` / `pydantic-settings 2.14.2` | Request/response DTOs, cross-field validators, `.env` loading |
| **Cloud BaaS / Database** | Supabase (`supabase-py 2.31.0`) / PostgreSQL | Managed PostgreSQL, JSONB storage, Auth JWTs, and Row-Level Security |
| **WebSocket & Uploads** | `websockets 15.0.1` / `python-multipart 0.0.32` | Live camera frame streaming and chunked video/image ingestion |
| **LLM Cloud Clients** | `groq 1.7.0` / `google-genai 3.5.0` | Primary (Qwen/Allam) and secondary (Gemini 2.5 Flash) RAG inference |
| **Testing & Verification** | `unittest`, `TestClient`, `ws_test_client.py` | 80 automated tests across 7 files + live OpenCV WebSocket harness |

*Table 5.1 — Smart Fitness Backend Technology Stack and Development Environment*

---

## 5.2 Key Functionalities (Backend & Supabase Subsystems)

### 5.2.1 Application Bootstrap, Configuration, and Standardized API Envelope
`app/main.py` initializes thread limits (`OPENBLAS_NUM_THREADS=1`, `OMP_NUM_THREADS=1`, `MKL_NUM_THREADS=1`), loads cached `Settings` from `app/core/config.py`, configures `CORSMiddleware` safely (`allow_credentials=origins != ["*"]` to avoid browser rejections on wildcard origins), mounts all six routers under `/api/v1/*`, and exposes `/` and `/health` diagnostics reporting `is_supabase_configured()`.

`app/core/database.py` implements a lazy singleton `get_supabase_client()` that raises an explicit `RuntimeError` if `SUPABASE_URL` or `SUPABASE_KEY` is missing rather than fabricating dummy responses. All endpoints return `StandardResponse[T]` (`app/models/schemas.py`) containing `{success, data, error, message}`.

### 5.2.2 Authentication & Onboarding Service (`app/routers/auth.py`)
- **`POST /api/v1/auth/signup`**: Validates email syntax and minimum 6-character passwords, invokes `get_supabase_client().auth.sign_up(...)` with `full_name` metadata, and returns `user_id`, `email`, `access_token`, and `refresh_token`. Never returns fabricated user records when credentials are omitted.
- **`POST /api/v1/auth/onboarding`**: Accepts `UserProfileOnboarding`, enforces location-specific training day bounds via `@model_validator` (Gym: `2`–`5` days; Home: `2`–`6` days), computes BMI, BMR (Mifflin-St Jeor), and TDEE, and calls `save_profile()` to upsert the record into `public.profiles` keyed by the authenticated Supabase Auth UUID (`on_conflict="id"`).
- **`GET /api/v1/auth/profile/{profile_id}`**: Validates UUID format and retrieves the user profile from `public.profiles`.

### 5.2.3 Schema-Aware Persistence Engine (`app/services/persistence.py`)
Every Supabase write in `persistence.py` returns a structured status dictionary (`{saved, table, id, row, warning}`) so routers report partial successes or database errors honestly:
- **Multi-Tier Fallback on `pose_analysis`:** `save_pose_analysis()` attempts to insert the full `extended_v2` payload (including Vision v4.5 columns `hold_seconds`, `left_angles`, `right_angles`, `mistakes`, `coach_summary`, `lang`). If PostgREST raises a missing-column error (`PGRST204` or `schema cache`), `_is_missing_column()` triggers a downgrade to `extended_v1` (v1 landmark/angle columns), and if needed to `base` (summary-only columns), attaching an actionable migration warning rather than losing workout data. Non-schema errors fail immediately without silent downgrades.
- **Similar Backward-Compatible Guards:** `save_generated_plan()` and `save_profile()` detect missing `training_location`/`training_days` columns on un-migrated instances and fall back cleanly.
- **Automatic Exercise ID Resolution & Dual-ID Chat Persistence:** `_lookup_exercise_id()` performs case-insensitive `ilike` lookups against `public.exercises` when logging workouts (`save_workout_log()`). `save_ai_interaction()` routes integer IDs to `user_id` and UUID strings to `user_uuid`, retrying cleanly without foreign keys if an unlinked ID would violate constraints.

### 5.2.4 Asynchronous Video Upload & Headless CV Pipeline (`app/routers/workouts.py`, `app/services/cv_module.py`)
- **`POST /api/v1/workouts/analyze-video`**: Validates the `exercise_type` against `parse_exercise_name()`, strips client directory paths via `os.path.basename`, checks `ALLOWED_VIDEO_EXTENSIONS` (`.mp4`, `.mov`, `.avi`, `.mkv`, `.webm`, `.m4v`, `.3gp`, `.mpeg`, `.mpg`), generates a server-side `uuid.uuid4().hex` filename in `TEMP_VIDEO_DIR`, streams the file in `1 MB` chunks while enforcing `MAX_UPLOAD_MB` (`100 MB`) and rejecting 0-byte uploads, and enqueues `process_video_background` in FastAPI `BackgroundTasks`.
- **Headless Execution & Guaranteed Cleanup (`cv_module.py`):** Runs `PoseAnalyzer(enable_audio=False, lang=resolved_lang).process_stream(..., show_preview=False)`. Differentiates rep-based exercises from hold exercises (`Plank`, `Wall Sit`) when computing scores and log counts, persists records to `pose_analysis`, `workouts`, and `workout_logs` (only writing workout/log rows if `log_reps > 0`), and guarantees deletion of the temporary video file inside a `finally` block.
- **Workout & Telemetry Retrieval:** Exposes paginated `GET /api/v1/workouts`, `/logs`, `/{workout_id}`, `/pose-analysis` (filterable by `exercise_name`, `source_filename`, `analysis_id`), `/pose-analysis/latest`, and `/pose-analysis/{analysis_id}`.

### 5.2.5 Real-Time WebSocket Exercise Tracking Engine (`app/routers/live_cv.py`)
- **WebSocket Lifecycle (`/api/v1/live/ws/track/{exercise_name}`):** Managed by `ConnectionManager`. Rejects unsupported exercise names with `code=1008` and a list of valid exercises. Instantiates `LiveWorkoutSession`, accepting both JSON text frames (`{"frame": "<base64>"}`) and raw binary JPEG/PNG bytes.
- **Frame Processing & Throttling:** `LiveWorkoutSession.process_frame()` tracks monotonic `ts_ms` deltas, serializes 33 landmarks with normalized and pixel coordinates (`x_px`, `y_px`), computes active-side or bilateral front-view angles, enforces a `0.5 s` coaching throttle (continuous for `Plank` / `Wall Sit`), maps `tip_key` to `faulty_joint` (`wrist`, `knee`, `hip`, `elbow`, `shoulder`, `neck`, `body`), and updates `RepetitionState`. Malformed frames return an error JSON without terminating the socket.
- **Zero-Ghost Disconnect Persistence:** In the WebSocket `finally` block, `session.persist()` skips database writes if zero repetitions and zero hold seconds were recorded, preventing empty camera sessions from polluting user history. When reps/hold > 0, it persists to `pose_analysis`, `workouts`, and `workout_logs` and logs full or partial save counts (`saved_components / 3`).
- **Single-Frame & Metadata Endpoints:** `GET /api/v1/live/exercises` returns bilingual metadata for all 16 exercises; `GET /api/v1/live/info` documents the WebSocket contract; `POST /api/v1/live/analyze-frame` processes a single uploaded image and optionally draws the skeleton and joint angles (`include_overlay=True`) as a base64 JPEG.

### 5.2.6 Recommendation System API Gateway & Hybrid Feedback Repository (`app/routers/recommendation.py`, `app/recommendation/feedback_system.py`)
- **Unified `/api/v1/rec/*` Gateway:** Initializes module-level singletons connecting `ExerciseDataLoader`, `HomeExerciseDataLoader`, `HomeSplitDataLoader`, `UserPreferenceLearner`, `AdaptiveWorkoutEngine`, `MLProgressionService`, `FoodReplacementService`, `IntraSetProgressionEngine`, and `RecommendationSystem` to `SupabaseFeedbackRepository`.
- **Plan Generation & Persistence (`POST /api/v1/rec/recommend`):** Runs the full adaptive pipeline and automatically persists the output (`model_dump(mode="json")`) to `generated_plans` with `plan_type=f"adaptive_{request.training_location}_recommendation"` and `model_used="RandomForest_v1.0_MifflinStJeor"`.
- **Hybrid `SupabaseFeedbackRepository`:** Implements the `FeedbackRepository` interface by writing to an in-memory cache (`_memory`) alongside Supabase (`workout_feedback` and `user_preferences`), automatically tagging `training_location` as `"home"` for exercise IDs `>= 1001`, persisting `blocked_exercises` arrays, and falling back seamlessly to memory if Supabase is unreachable.
- **Intra-Set Persistence & Home Catalog Mapping:** `POST /api/v1/rec/workout/set-progression` evaluates live set strain and logs recommendations to `set_progression_logs`. `GET /api/v1/rec/home/exercises` maps all 16 Home exercises to Vision `cv_exercise_key` identifiers via `_HOME_TO_CV_KEY`, and `GET /api/v1/rec/home/splits` exposes 2–6 day Home training split templates. `GET /api/v1/rec/plans/user/{user_id}` queries saved plans across both column and JSON metadata matches.

### 5.2.7 Multilingual RAG Chatbot Backend & 3-Tier LLM Failover (`app/routers/ai_assistant.py`, `app/chatbot/chatbot_engine.py`, `app/chatbot/bot_tools.py`)
- **Session Memory & Biometric Extraction:** `ChatSession` retains the last 20 conversation turns and applies Arabic/English regex extraction (`update_state_from_text`) for sex, weight, height, age, goal (`cutting`, `bulking`, `maintenance`), and weekly training days.
- **Guardrails & Deterministic Calculator:** `ChatbotEngine.process_message()` first rejects off-topic queries (`guardrail_safety`). When personal calorie/macro calculation is requested and biometrics are complete, it executes `calculate_biometrics_and_calories` (`deterministic_scientific_calculator`) without invoking an LLM, or prompts for missing fields (`slot_filling_inquiry`).
- **3-Tier Provider Failover:** For open-ended nutrition, food replacement, and exercise questions, the engine retrieves top-10 grounded context records from `knowledge_base` and cascades through: (1) **Groq** (`qwen/qwen3.8-27b`, then `allam-2-7b` at `temperature=0.3`), (2) **Google Gemini** (`gemini-2.5-flash`), and (3) **Deterministic RAG Agent** (`_generate_deterministic_rag_response`) supporting Arabic food alternatives, Egyptian food macros, Home vs. Gym exercise isolation, and NSCA/ACSM training splits.
- **Audit Persistence:** `/api/v1/ai/chat` logs every turn to `public.ai_interactions` (non-blocking) with `type=f"chatbot_{engine_used}"`, while `/api/v1/ai/chat/clear` and `/api/v1/ai/history` manage session memory and historical retrieval.

### 5.2.8 Supabase Database Migrations & Row-Level Security Implementation
All database infrastructure is codified across four idempotent SQL scripts executed in the Supabase SQL Editor:
- **`supabase_schema.sql`**: Creates the `pgcrypto` extension and the 17 foundational tables, safely attaches `profiles_id_fkey` to `auth.users(id)` only when no orphan rows exist, adds v1 `pose_analysis` landmark/angle columns (`ADD COLUMN IF NOT EXISTS`), creates initial B-tree indexes, defines `public.current_app_user_id()`, enables RLS on all 17 tables, drops legacy permissive policies, and grants least-privilege permissions to `anon` and `authenticated`.
- **`supabase_fix_rls.sql`**: Dedicated security hardening migration for existing deployments that ensures RLS is enabled on all 17 base tables, purges legacy permissive policies inside a `DO $$` block, recreates `current_app_user_id()`, and applies standardized ownership policies via dynamic PL/pgSQL `FOREACH` loops.
- **`supabase_recommendation_migration.sql`**: Introduces `user_preferences`, `workout_feedback`, and `set_progression_logs`, adds `user_uuid` to `ai_interactions`, enables RLS with `auth.uid()::text = user_id` policies, and grants `authenticated` CRUD privileges.
- **`supabase_v2_rec_cv_migration.sql`**: Unified v2 migration adding Vision v4.5 telemetry columns to `pose_analysis`, upserting the 16-exercise bilingual CV/Home catalog (`home_exercise_id` `1001`–`1016`) on `public.exercises`, adding `training_location` and `training_days` with `CHECK` constraints across `profiles`, `workout_feedback`, `workout_plans`, and `generated_plans`, creating composite v2 indexes, and upgrading adaptive RLS policies to use the `initPlan`-optimized `(select auth.uid())::text = user_id` predicate.

### 5.2.9 Complete RESTful & WebSocket API Reference (38 Endpoints)

| Method / Protocol | Endpoint Path | Router Module | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/` | `main` | Root health check and Supabase configuration status |
| `GET` | `/health` | `main` | Service health probe (`smart-fitness-backend`, version, DB status) |
| `POST` | `/api/v1/auth/signup` | `auth` | Register user via Supabase Auth and return tokens |
| `POST` | `/api/v1/auth/onboarding` | `auth` | Validate Gym/Home onboarding, compute BMI/BMR/TDEE, upsert `profiles` |
| `GET` | `/api/v1/auth/profile/{profile_id}` | `auth` | Fetch user profile by UUID from `profiles` |
| `POST` | `/api/v1/workouts/analyze-video` | `workouts` | Stream-upload video (max 100 MB) and trigger headless background CV analysis |
| `POST` | `/api/v1/workouts/log` | `workouts` | Log manual workout into `workout_logs` and `workouts` |
| `GET` | `/api/v1/workouts` | `workouts` | List paginated workouts (optional UUID `user_id` filter) |
| `GET` | `/api/v1/workouts/logs` | `workouts` | List paginated `workout_logs` (optional integer `user_id` filter) |
| `GET` | `/api/v1/workouts/pose-analysis` | `workouts` | List `pose_analysis` records (filterable by exercise, filename, `analysis_id`) |
| `GET` | `/api/v1/workouts/pose-analysis/latest` | `workouts` | Retrieve the most recent `pose_analysis` record |
| `GET` | `/api/v1/workouts/pose-analysis/{analysis_id}` | `workouts` | Retrieve a specific `pose_analysis` record by integer ID |
| `GET` | `/api/v1/workouts/{workout_id}` | `workouts` | Retrieve a single workout summary by UUID |
| `GET` | `/api/v1/live/exercises` | `live_cv` | Return bilingual metadata for all 16 supported CV exercises |
| `GET` | `/api/v1/live/info` | `live_cv` | Return WebSocket protocol specification and supported exercises |
| `POST` | `/api/v1/live/analyze-frame` | `live_cv` | Analyze single image frame with optional base64 JPEG skeleton overlay |
| `WS` | `/api/v1/live/ws/track/{exercise_name}` | `live_cv` | Real-time bidirectional frame streaming, coaching tips, and disconnect persistence |
| `POST` | `/api/v1/nutrition/generate-plan` | `nutrition` | Generate baseline BMR/TDEE plan and persist to `nutrition_plans` + `generated_plans` |
| `POST` | `/api/v1/ai/chat` | `ai_assistant` | Multilingual RAG + 3-tier LLM fitness coach with Supabase logging |
| `POST` | `/api/v1/ai/chat/clear` | `ai_assistant` | Reset in-memory conversation state for a `session_id` |
| `GET` | `/api/v1/ai/history` | `ai_assistant` | Retrieve paginated chat history from `ai_interactions` |
| `GET` | `/api/v1/rec/health` | `recommendation` | Check recommendation engine and ML model readiness |
| `POST` | `/api/v1/rec/recommend` | `recommendation` | Run full adaptive workout + nutrition pipeline and save to `generated_plans` |
| `POST` | `/api/v1/rec/feedback/workout` | `recommendation` | Record workout feedback, update `user_preferences`, return adaptive action |
| `GET` | `/api/v1/rec/feedback/user/{user_id}` | `recommendation` | Retrieve chronological workout feedback history for a user |
| `GET` | `/api/v1/rec/preferences/user/{user_id}` | `recommendation` | Retrieve learned `UserPreferenceProfile` |
| `POST` | `/api/v1/rec/workout/adapt` | `recommendation` | Adapt a workout plan using learned preferences and safety substitutions |
| `POST` | `/api/v1/rec/workout/set-progression` | `recommendation` | Evaluate live set strain and persist calibration to `set_progression_logs` |
| `GET` | `/api/v1/rec/home/exercises` | `recommendation` | List 16 Home exercises mapped to Vision `cv_exercise_key` values |
| `GET` | `/api/v1/rec/home/splits` | `recommendation` | List Home training split templates (2–6 days/week) |
| `GET` | `/api/v1/rec/plans/user/{user_id}` | `recommendation` | Fetch latest saved recommendation plans for a user from Supabase |
| `POST` | `/api/v1/rec/ml/predict` | `recommendation` | Run single ML workout progression prediction |
| `GET` | `/api/v1/rec/ml/status` | `recommendation` | Retrieve ML model availability and metadata |
| `POST` | `/api/v1/rec/ml/train` | `recommendation` | Trigger retraining of the Random Forest progression model |
| `GET` | `/api/v1/rec/ml/metrics` | `recommendation` | Retrieve ML cross-validation accuracy, F1, and classification metrics |
| `GET` | `/api/v1/rec/ml/feature-importance` | `recommendation` | Retrieve ML model feature importance scores |
| `POST` | `/api/v1/rec/nutrition/replace` | `recommendation` | Find nutritionally compatible food replacement candidates |
| `POST` | `/api/v1/rec/nutrition/replace/apply` | `recommendation` | Apply a chosen food replacement and recalculate meal/macro totals |

*Table 5.2 — Complete RESTful and WebSocket API Endpoints Reference (38 Endpoints)*

### 5.2.10 Companion Subsystems Integration Placeholders

> **[Integration Placeholder — Computer Vision Team]**  
> Insert detailed implementation of `app/services/cv_engine.py` (`PoseAnalyzer`, MediaPipe 33-landmark extraction, DTW form scoring against `.npy` references, bilateral angle math, repetition state machine, and hold-exercise coaching).

> **[Integration Placeholder — Machine Learning & Recommendation Team]**  
> Insert detailed implementation of `app/recommendation/` (`workout_engine.py`, `home_workout_engine.py`, `nutrition_engine.py`, `ml_progression.py`, `set_progression.py`, `food_replacement_service.py`, `calculators.py`, and synthetic dataset training).

> **[Integration Placeholder — Frontend Team]**  
> Insert detailed implementation of the Flutter client application, state management, Supabase Auth client integration, REST API consumption, and real-time WebSocket skeleton rendering.

---

## 5.3 Implementation Challenges

Developing the backend and cloud persistence infrastructure for a multi-team AI fitness platform introduced seven non-trivial engineering challenges, summarized below alongside the implemented solutions:

### 5.3.1 Schema Drift During Rolling Deployments (`PGRST204` Errors)
- **Challenge:** As the CV and Recommendation modules evolved from v1 to v2 (adding `hold_seconds`, `left_angles`, `right_angles`, `mistakes`, `coach_summary`, `lang`, and `training_location`), environments where SQL migrations had not yet been executed threw PostgREST `PGRST204` schema-cache errors, risking complete loss of workout sessions.
- **Solution:** Implemented multi-tier schema-aware fallback in `app/services/persistence.py` (`_is_missing_column()`), stepping down gracefully from `extended_v2` → `extended_v1` → `base` on `pose_analysis` and omitting missing v2 columns on `profiles`/`generated_plans`/`workout_feedback` while returning clear migration warnings.

### 5.3.2 Bridging Dual Identity Models Under Strict Row-Level Security
- **Challenge:** Legacy fitness tables (`workout_logs`, `pose_analysis`, `nutrition_plans`) used `BIGINT user_id` referencing `public.users`, whereas Supabase Auth and newer tables (`profiles`, `workouts`, `generated_plans`) used `UUID` referencing `auth.users`. Securing all tables with RLS without breaking legacy ownership required bridging both identity models safely.
- **Solution:** Implemented `public.current_app_user_id()` (`STABLE SECURITY DEFINER`, `SET search_path = public`) in `supabase_schema.sql` and `supabase_fix_rls.sql` to resolve `auth.jwt() ->> 'email'` to `public.users.id`, and used `(select auth.uid())::text = user_id` on text-keyed adaptive tables to optimize PostgreSQL `initPlan` evaluation.

### 5.3.3 Blocking Request Timeouts, Path Traversal, and Disk Leaks on Video Uploads
- **Challenge:** Synchronous CV video processing blocks HTTP workers for tens of seconds, raw client filenames risk path-traversal overwrites, and large uploads can exhaust memory or leave orphaned files after exceptions.
- **Solution:** `POST /api/v1/workouts/analyze-video` validates extensions against an explicit whitelist, generates `uuid.uuid4().hex` server filenames, streams uploads in `1 MB` chunks enforcing `MAX_UPLOAD_MB` (`100 MB`), delegates CV inference to `BackgroundTasks`, and guarantees file cleanup in a `finally` block inside `cv_module.py`.

### 5.3.4 Stateful WebSocket Sessions & Ghost Record Prevention
- **Challenge:** Users frequently open the live AI camera to check framing and disconnect without performing any repetitions or holds. Persisting every disconnect would pollute user workout histories with empty `0-rep` rows.
- **Solution:** Added an explicit guard in `LiveWorkoutSession.persist()` (`if (is_hold and hold_seconds <= 0.0) or (not is_hold and total <= 0): return {"saved": False, "reason": "No repetitions recorded"}`), isolated frame-decoding exceptions so malformed frames do not drop active sockets, and reported partial multi-table persistence (`saved_components / 3`) transparently.

### 5.3.5 Low-Latency & Offline-Resilient Adaptive Feedback Persistence
- **Challenge:** The ML recommendation engine (`UserPreferenceLearner`, `AdaptiveWorkoutEngine`) performs repeated preference lookups during plan adaptation; synchronous database round-trips on every check or transient Supabase outages could degrade responsiveness or break recommendation endpoints.
- **Solution:** Engineered `SupabaseFeedbackRepository` (`app/recommendation/feedback_system.py`) as a hybrid write-through/cache-aside repository backed by `InMemoryFeedbackRepository`, ensuring fast in-memory reads, durable Supabase `upsert`/`insert` writes, and graceful fallback when offline.

### 5.3.6 LLM Provider Latency, Rate Limits, and Hallucinations in Bilingual Coaching
- **Challenge:** External LLM APIs suffer intermittent timeouts, rate limits, or missing API keys, and ungrounded LLMs frequently hallucinate calorie counts or non-existent gym exercises.
- **Solution:** Built a 3-tier failover pipeline in `ChatbotEngine`: deterministic domain guardrails and Mifflin-St Jeor calculations run locally first; open-ended queries inject top-10 retrieved RAG facts and cascade through Groq (`qwen/qwen3.8-27b`, `allam-2-7b` with `timeout=6.0`, `max_retries=1`) → Gemini (`gemini-2.5-flash`) → Deterministic RAG Agent, guaranteeing 100% availability.

### 5.3.7 Windows Thread Contention & Browser CORS Credential Constraints
- **Challenge:** Running OpenBLAS/NumPy alongside multi-threaded FastAPI/Uvicorn workers on Windows caused memory/thread contention, while combining `allow_origins=["*"]` with `allow_credentials=True` violates browser CORS specifications.
- **Solution:** Pinned `OPENBLAS_NUM_THREADS`, `OMP_NUM_THREADS`, and `MKL_NUM_THREADS` to `"1"` at the top of `app/main.py` before any scientific imports, and enforced `allow_credentials=origins != ["*"]` via `CORS_ORIGINS` settings.

| # | Challenge | Root Cause | Implemented Backend Solution |
| :---: | :--- | :--- | :--- |
| 1 | Schema Drift (`PGRST204`) | Un-migrated v1/v2 Supabase columns | Multi-tier payload fallback in `persistence.py` |
| 2 | Dual Identity under RLS | Legacy `BIGINT` vs. Supabase Auth `UUID` | `current_app_user_id()` `SECURITY DEFINER` bridge + `initPlan` RLS |
| 3 | Blocking & Unsafe Video Uploads | Heavy CV inference + raw filenames | 1 MB chunked streaming, UUID filenames, `BackgroundTasks`, `finally` cleanup |
| 4 | Ghost WebSocket Records | Camera opened/closed with 0 reps | `persist()` rep/hold > 0 guard + partial-save reporting |
| 5 | Adaptive Latency & Outages | Frequent preference lookups | Hybrid `SupabaseFeedbackRepository` with memory cache |
| 6 | LLM Outages & Hallucination | External API limits + ungrounded prompts | 3-tier Groq → Gemini → Deterministic RAG failover |
| 7 | Windows Threads & CORS | OpenBLAS contention + wildcard credentials | Startup thread-pinning (`=1`) + `origins != ["*"]` guard |

*Table 5.3 — Summary of Key Backend Implementation Challenges and Architectural Solutions*
