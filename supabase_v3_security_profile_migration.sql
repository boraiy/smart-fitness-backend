-- ============================================================================
-- Smart Fitness v3 — security/profile migration (idempotent, safe to re-run)
-- Run AFTER supabase_schema.sql, supabase_recommendation_migration.sql and
-- supabase_v2_rec_cv_migration.sql, in Supabase -> SQL Editor.
--
-- What it does:
--   1. profiles.onboarding_completed + training_location/training_days checks
--   2. user_uuid (auth owner) on pose_analysis / workout_logs / nutrition_plans
--      so the backend can enforce per-user ownership (legacy int user_id kept)
--   3. Force-refreshes the 16 verified exercise video URLs (oEmbed-checked
--      2026-12-23; see README exercise table)
--   4. RLS own-row policies for the tables above (client access); the backend
--      server key bypasses RLS and enforces JWT ownership in FastAPI.
--
-- Rollback (manual, only if needed — loses the new columns' data):
--   ALTER TABLE public.profiles DROP COLUMN IF EXISTS onboarding_completed;
--   ALTER TABLE public.pose_analysis DROP COLUMN IF EXISTS user_uuid;
--   ALTER TABLE public.workout_logs DROP COLUMN IF EXISTS user_uuid;
--   ALTER TABLE public.nutrition_plans DROP COLUMN IF EXISTS user_uuid;
--   -- Video URLs: re-run supabase_v2_rec_cv_migration.sql section 2 values.
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- 1) Profile onboarding + home/gym preference -------------------------------
ALTER TABLE public.profiles
    ADD COLUMN IF NOT EXISTS onboarding_completed BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE public.profiles
    ADD COLUMN IF NOT EXISTS training_location TEXT DEFAULT 'gym';
ALTER TABLE public.profiles
    ADD COLUMN IF NOT EXISTS training_days INTEGER DEFAULT 4;
-- Existing profiles already finished onboarding under the old flow.
UPDATE public.profiles SET onboarding_completed = true
WHERE onboarding_completed = false AND age IS NOT NULL;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint
                   WHERE conname = 'profiles_training_location_check'
                     AND conrelid = 'public.profiles'::regclass) THEN
        ALTER TABLE public.profiles
            ADD CONSTRAINT profiles_training_location_check
            CHECK (training_location IN ('gym', 'home'));
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_constraint
                   WHERE conname = 'profiles_training_days_check'
                     AND conrelid = 'public.profiles'::regclass) THEN
        ALTER TABLE public.profiles
            ADD CONSTRAINT profiles_training_days_check
            CHECK (training_days BETWEEN 2 AND 6);
    END IF;
END
$$;

-- 2) Auth-owner columns ------------------------------------------------------
ALTER TABLE public.pose_analysis
    ADD COLUMN IF NOT EXISTS user_uuid UUID REFERENCES auth.users(id) ON DELETE SET NULL;
ALTER TABLE public.workout_logs
    ADD COLUMN IF NOT EXISTS user_uuid UUID REFERENCES auth.users(id) ON DELETE SET NULL;
ALTER TABLE public.nutrition_plans
    ADD COLUMN IF NOT EXISTS user_uuid UUID REFERENCES auth.users(id) ON DELETE SET NULL;
ALTER TABLE public.ai_interactions
    ADD COLUMN IF NOT EXISTS user_uuid UUID REFERENCES auth.users(id) ON DELETE SET NULL;

CREATE INDEX IF NOT EXISTS idx_pose_analysis_user_uuid
    ON public.pose_analysis (user_uuid, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_workout_logs_user_uuid
    ON public.workout_logs (user_uuid);
CREATE INDEX IF NOT EXISTS idx_nutrition_plans_user_uuid
    ON public.nutrition_plans (user_uuid);
CREATE INDEX IF NOT EXISTS idx_ai_interactions_user_uuid_v3
    ON public.ai_interactions (user_uuid);
CREATE INDEX IF NOT EXISTS idx_generated_plans_user_created
    ON public.generated_plans (user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_workouts_user_created
    ON public.workouts (user_id, created_at DESC);

-- 3) Verified 16 exercise videos (force update, not COALESCE) ----------------
UPDATE public.exercises AS e
SET video_url = v.video_url
FROM (VALUES
    ('bicep_curl',      'https://www.youtube.com/watch?v=MKWBV29S6c0'),
    ('hammer_curl',     'https://www.youtube.com/watch?v=Hy5L3-QJETc'),
    ('squat',           'https://www.youtube.com/watch?v=8uoaYwS6iFM'),
    ('wall_sit',        'https://www.youtube.com/watch?v=cWTZ8Am1Ee0'),
    ('lunge',           'https://www.youtube.com/watch?v=HIM0GrawvAU'),
    ('glute_bridge',    'https://www.youtube.com/watch?v=LORVjN2bg5o'),
    ('push_up',         'https://www.youtube.com/watch?v=pKZ-lkKKMws'),
    ('chest_fly',       'https://www.youtube.com/watch?v=rk8YayRoTRQ'),
    ('superman',        'https://www.youtube.com/watch?v=nuKDHrBlpFs'),
    ('bent_over_row',   'https://www.youtube.com/watch?v=6gvmcqr226U'),
    ('shoulder_press',  'https://www.youtube.com/watch?v=k6tzKisR3NY'),
    ('lateral_raise',   'https://www.youtube.com/watch?v=Kl3LEzQ5Zqs'),
    ('dips',            'https://www.youtube.com/watch?v=4ua3MzaU0QU'),
    ('overhead_tricep', 'https://www.youtube.com/watch?v=b_r_LW4HEcM'),
    ('plank',           'https://www.youtube.com/watch?v=v25dawSzRTM'),
    ('leg_raise',       'https://www.youtube.com/watch?v=3oIpxsn6FxQ')
) AS v(exercise_key, video_url)
WHERE e.exercise_key = v.exercise_key;

-- 4) RLS own-row policies (idempotent drop + create) -------------------------
ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.pose_analysis ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.workout_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.nutrition_plans ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.ai_interactions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.generated_plans ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.workouts ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.exercises ENABLE ROW LEVEL SECURITY;

DO $$
DECLARE t TEXT;
BEGIN
    FOREACH t IN ARRAY ARRAY['profiles','pose_analysis','workout_logs',
                             'nutrition_plans','ai_interactions',
                             'generated_plans','workouts']
    LOOP
        EXECUTE format('DROP POLICY IF EXISTS %I ON public.%I', t || '_select_own_v3', t);
        EXECUTE format('DROP POLICY IF EXISTS %I ON public.%I', t || '_insert_own_v3', t);
        EXECUTE format('DROP POLICY IF EXISTS %I ON public.%I', t || '_update_own_v3', t);
        EXECUTE format('DROP POLICY IF EXISTS %I ON public.%I', t || '_delete_own_v3', t);
    END LOOP;
END
$$;

-- profiles: id is the auth user id
CREATE POLICY "profiles_select_own_v3" ON public.profiles
    FOR SELECT TO authenticated USING ((select auth.uid()) = id);
CREATE POLICY "profiles_insert_own_v3" ON public.profiles
    FOR INSERT TO authenticated WITH CHECK ((select auth.uid()) = id);
CREATE POLICY "profiles_update_own_v3" ON public.profiles
    FOR UPDATE TO authenticated
    USING ((select auth.uid()) = id) WITH CHECK ((select auth.uid()) = id);
CREATE POLICY "profiles_delete_own_v3" ON public.profiles
    FOR DELETE TO authenticated USING ((select auth.uid()) = id);

-- user_uuid-owned tables
CREATE POLICY "pose_analysis_select_own_v3" ON public.pose_analysis
    FOR SELECT TO authenticated USING ((select auth.uid()) = user_uuid);
CREATE POLICY "pose_analysis_insert_own_v3" ON public.pose_analysis
    FOR INSERT TO authenticated WITH CHECK ((select auth.uid()) = user_uuid);
CREATE POLICY "pose_analysis_update_own_v3" ON public.pose_analysis
    FOR UPDATE TO authenticated
    USING ((select auth.uid()) = user_uuid) WITH CHECK ((select auth.uid()) = user_uuid);
CREATE POLICY "pose_analysis_delete_own_v3" ON public.pose_analysis
    FOR DELETE TO authenticated USING ((select auth.uid()) = user_uuid);

CREATE POLICY "workout_logs_select_own_v3" ON public.workout_logs
    FOR SELECT TO authenticated USING ((select auth.uid()) = user_uuid);
CREATE POLICY "workout_logs_insert_own_v3" ON public.workout_logs
    FOR INSERT TO authenticated WITH CHECK ((select auth.uid()) = user_uuid);
CREATE POLICY "workout_logs_update_own_v3" ON public.workout_logs
    FOR UPDATE TO authenticated
    USING ((select auth.uid()) = user_uuid) WITH CHECK ((select auth.uid()) = user_uuid);
CREATE POLICY "workout_logs_delete_own_v3" ON public.workout_logs
    FOR DELETE TO authenticated USING ((select auth.uid()) = user_uuid);

CREATE POLICY "nutrition_plans_select_own_v3" ON public.nutrition_plans
    FOR SELECT TO authenticated USING ((select auth.uid()) = user_uuid);
CREATE POLICY "nutrition_plans_insert_own_v3" ON public.nutrition_plans
    FOR INSERT TO authenticated WITH CHECK ((select auth.uid()) = user_uuid);
CREATE POLICY "nutrition_plans_update_own_v3" ON public.nutrition_plans
    FOR UPDATE TO authenticated
    USING ((select auth.uid()) = user_uuid) WITH CHECK ((select auth.uid()) = user_uuid);
CREATE POLICY "nutrition_plans_delete_own_v3" ON public.nutrition_plans
    FOR DELETE TO authenticated USING ((select auth.uid()) = user_uuid);

CREATE POLICY "ai_interactions_select_own_v3" ON public.ai_interactions
    FOR SELECT TO authenticated USING ((select auth.uid()) = user_uuid);
CREATE POLICY "ai_interactions_insert_own_v3" ON public.ai_interactions
    FOR INSERT TO authenticated WITH CHECK ((select auth.uid()) = user_uuid);
CREATE POLICY "ai_interactions_update_own_v3" ON public.ai_interactions
    FOR UPDATE TO authenticated
    USING ((select auth.uid()) = user_uuid) WITH CHECK ((select auth.uid()) = user_uuid);
CREATE POLICY "ai_interactions_delete_own_v3" ON public.ai_interactions
    FOR DELETE TO authenticated USING ((select auth.uid()) = user_uuid);

-- user_id (uuid) owned tables
CREATE POLICY "generated_plans_select_own_v3" ON public.generated_plans
    FOR SELECT TO authenticated USING ((select auth.uid()) = user_id);
CREATE POLICY "generated_plans_insert_own_v3" ON public.generated_plans
    FOR INSERT TO authenticated WITH CHECK ((select auth.uid()) = user_id);
CREATE POLICY "generated_plans_update_own_v3" ON public.generated_plans
    FOR UPDATE TO authenticated
    USING ((select auth.uid()) = user_id) WITH CHECK ((select auth.uid()) = user_id);
CREATE POLICY "generated_plans_delete_own_v3" ON public.generated_plans
    FOR DELETE TO authenticated USING ((select auth.uid()) = user_id);

CREATE POLICY "workouts_select_own_v3" ON public.workouts
    FOR SELECT TO authenticated USING ((select auth.uid()) = user_id);
CREATE POLICY "workouts_insert_own_v3" ON public.workouts
    FOR INSERT TO authenticated WITH CHECK ((select auth.uid()) = user_id);
CREATE POLICY "workouts_update_own_v3" ON public.workouts
    FOR UPDATE TO authenticated
    USING ((select auth.uid()) = user_id) WITH CHECK ((select auth.uid()) = user_id);
CREATE POLICY "workouts_delete_own_v3" ON public.workouts
    FOR DELETE TO authenticated USING ((select auth.uid()) = user_id);

-- Exercises catalog is public reference data
DROP POLICY IF EXISTS "exercises_select_public_v3" ON public.exercises;
CREATE POLICY "exercises_select_public_v3" ON public.exercises
    FOR SELECT TO anon, authenticated USING (true);

GRANT USAGE ON SCHEMA public TO anon, authenticated;
GRANT SELECT ON public.exercises TO anon, authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON
    public.profiles, public.pose_analysis, public.workout_logs,
    public.nutrition_plans, public.ai_interactions,
    public.generated_plans, public.workouts
TO authenticated;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO authenticated;

-- Verification
SELECT exercise_key, video_url FROM public.exercises
WHERE exercise_key IS NOT NULL ORDER BY home_exercise_id;
