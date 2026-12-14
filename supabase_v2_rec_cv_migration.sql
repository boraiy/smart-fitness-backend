-- ============================================================================
-- Smart Fitness - Unified v2 Migration (Recommendation System + Vision v4.5)
-- Run in Supabase -> SQL Editor (100% idempotent — safe to re-run).
--
-- Covers:
--   1. Vision v4.5 columns & indexes on public.pose_analysis
--      (hold_seconds for Plank/Wall Sit, bilateral left/right angles,
--       mistakes map, coach_summary JSONB, and lang).
--   2. Unified 16-Exercise Catalog on public.exercises (mapping CV keys and
--      Home Workout IDs 1001..1016 with Arabic & English names).
--   3. Recommendation System Home vs Gym Isolation:
--      - Ensures user_preferences, workout_feedback, set_progression_logs exist
--      - Adds training_location ('gym' | 'home') & training_days (2..6)
--   4. Row Level Security (RLS) policies & explicit role grants.
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- ---------------------------------------------------------------------------
-- 1. Vision v4.5 upgrades on public.pose_analysis
-- ---------------------------------------------------------------------------
ALTER TABLE public.pose_analysis
    ADD COLUMN IF NOT EXISTS hold_seconds DOUBLE PRECISION DEFAULT 0;
ALTER TABLE public.pose_analysis
    ADD COLUMN IF NOT EXISTS left_angles JSONB DEFAULT '{}'::jsonb;
ALTER TABLE public.pose_analysis
    ADD COLUMN IF NOT EXISTS right_angles JSONB DEFAULT '{}'::jsonb;
ALTER TABLE public.pose_analysis
    ADD COLUMN IF NOT EXISTS mistakes JSONB DEFAULT '{}'::jsonb;
ALTER TABLE public.pose_analysis
    ADD COLUMN IF NOT EXISTS coach_summary JSONB;
ALTER TABLE public.pose_analysis
    ADD COLUMN IF NOT EXISTS lang TEXT DEFAULT 'en';

CREATE INDEX IF NOT EXISTS idx_pose_analysis_user_exercise
    ON public.pose_analysis (user_id, exercise_name, created_at DESC);

-- ---------------------------------------------------------------------------
-- 2. Unified 16-Exercise Catalog on public.exercises
-- ---------------------------------------------------------------------------
ALTER TABLE public.exercises
    ADD COLUMN IF NOT EXISTS exercise_key TEXT;
ALTER TABLE public.exercises
    ADD COLUMN IF NOT EXISTS name_ar TEXT;
ALTER TABLE public.exercises
    ADD COLUMN IF NOT EXISTS muscle_ar TEXT;
ALTER TABLE public.exercises
    ADD COLUMN IF NOT EXISTS tracking_type TEXT DEFAULT 'reps';
ALTER TABLE public.exercises
    ADD COLUMN IF NOT EXISTS camera_view TEXT DEFAULT 'side';
ALTER TABLE public.exercises
    ADD COLUMN IF NOT EXISTS training_location TEXT DEFAULT 'both';
ALTER TABLE public.exercises
    ADD COLUMN IF NOT EXISTS home_exercise_id INTEGER;

CREATE UNIQUE INDEX IF NOT EXISTS idx_exercises_exercise_key
    ON public.exercises (exercise_key)
    WHERE exercise_key IS NOT NULL;

DO $$
DECLARE
    ex RECORD;
    existing_id BIGINT;
BEGIN
    FOR ex IN
        SELECT *
        FROM (
            VALUES
                ('bicep_curl',      'Bicep Curl',      'بايسبس كيرل (ثني الذراعين)',      'Biceps',              'البايسبس',                 'Home (Dumbbell / Band)',    'reps', 'side',  'both', 1001, 'https://www.youtube.com/watch?v=MKWBV29S6c0'),
                ('hammer_curl',     'Hammer Curl',     'هامر كيرل (قبضة المطرقة)',        'Biceps',              'البايسبس',                 'Home (Dumbbell / Band)',    'reps', 'side',  'both', 1002, 'https://www.youtube.com/watch?v=Hy5L3-QJETc'),
                ('squat',           'Squat',           'سكوات (القرفصاء)',               'Quads',               'الفخذ الأمامي',            'Bodyweight / Dumbbell',     'reps', 'side',  'both', 1003, 'https://www.youtube.com/watch?v=8uoaYwS6iFM'),
                ('wall_sit',        'Wall Sit',        'وول سيت (ثبات الحائط)',           'Quads',               'الفخذ الأمامي',            'Home (Bodyweight)',         'hold', 'side',  'home', 1004, 'https://www.youtube.com/watch?v=cWTZ8Am1Ee0'),
                ('lunge',           'Lunge',           'لانج (طعنات الساق)',              'Glutes & Hamstrings', 'المؤخرة والفخذ الخلفي',     'Bodyweight / Dumbbell',     'reps', 'side',  'both', 1005, 'https://www.youtube.com/watch?v=HIM0GrawvAU'),
                ('glute_bridge',    'Glute Bridge',    'جلوت بريدج (رفع الحوض)',          'Glutes & Hamstrings', 'المؤخرة والفخذ الخلفي',     'Home (Bodyweight)',         'reps', 'side',  'both', 1006, 'https://www.youtube.com/watch?v=LORVjN2bg5o'),
                ('push_up',         'Push Up',         'تمرين الضغط الكلاسيكي',          'Chest',               'الصدر',                    'Bodyweight',                'reps', 'side',  'both', 1007, 'https://www.youtube.com/watch?v=pKZ-lkKKMws'),
                ('chest_fly',       'Chest Fly',       'تفتيح الصدر (تشست فلاي)',         'Chest',               'الصدر',                    'Dumbbell / Band',           'reps', 'front', 'both', 1008, 'https://www.youtube.com/watch?v=rk8YayRoTRQ'),
                ('superman',        'Superman',        'تمرين سوبرمان للظهر',             'Back',                'الظهر',                    'Bodyweight',                'reps', 'side',  'both', 1009, 'https://www.youtube.com/watch?v=nuKDHrBlpFs'),
                ('bent_over_row',   'Bent-Over Row',   'سحب منحني للظهر (بنت أوفر رو)',   'Back',                'الظهر',                    'Dumbbell / Band / Barbell', 'reps', 'side',  'both', 1010, 'https://www.youtube.com/watch?v=6gvmcqr226U'),
                ('shoulder_press',  'Shoulder Press',  'دفع الكتف العلوي',                'Shoulders',           'الأكتاف',                  'Dumbbell / Band',           'reps', 'front', 'both', 1011, 'https://www.youtube.com/watch?v=k6tzKisR3NY'),
                ('lateral_raise',   'Lateral Raise',   'رفرفة جانبية للأكتاف',            'Shoulders',           'الأكتاف',                  'Dumbbell / Band',           'reps', 'front', 'both', 1012, 'https://www.youtube.com/watch?v=Kl3LEzQ5Zqs'),
                ('dips',            'Dips',            'غطس المقعد (ديبس)',               'Triceps',             'الترايسبس',                'Bodyweight / Chair',        'reps', 'side',  'both', 1013, 'https://www.youtube.com/watch?v=4ua3MzaU0QU'),
                ('overhead_tricep', 'Overhead Tricep', 'ترايسبس علوي خلف الرأس',          'Triceps',             'الترايسبس',                'Dumbbell / Band',           'reps', 'side',  'both', 1014, 'https://www.youtube.com/watch?v=b_r_LW4HEcM'),
                ('plank',           'Plank',           'تمرين البلانك (ثبات)',            'Core',                'البطن والجذع',             'Bodyweight',                'hold', 'side',  'both', 1015, 'https://www.youtube.com/watch?v=v25dawSzRTM'),
                ('leg_raise',       'Leg Raise',       'رفع الساقين (ليج ريز)',           'Core',                'البطن والجذع',             'Bodyweight',                'reps', 'side',  'both', 1016, 'https://www.youtube.com/watch?v=3oIpxsn6FxQ')
        ) AS t(exercise_key, name, name_ar, muscle_group, muscle_ar, equipment, tracking_type, camera_view, training_location, home_exercise_id, video_url)
    LOOP
        SELECT id INTO existing_id
        FROM public.exercises
        WHERE exercise_key = ex.exercise_key
           OR lower(name) = lower(ex.name)
        ORDER BY id
        LIMIT 1;

        IF existing_id IS NOT NULL THEN
            UPDATE public.exercises
            SET exercise_key      = ex.exercise_key,
                name_ar           = COALESCE(name_ar, ex.name_ar),
                muscle_group      = COALESCE(muscle_group, ex.muscle_group),
                muscle_ar         = ex.muscle_ar,
                equipment         = COALESCE(equipment, ex.equipment),
                tracking_type     = ex.tracking_type,
                camera_view       = ex.camera_view,
                training_location = ex.training_location,
                home_exercise_id  = ex.home_exercise_id,
                video_url         = COALESCE(NULLIF(video_url, ''), ex.video_url)
            WHERE id = existing_id;
        ELSE
            INSERT INTO public.exercises (
                exercise_key, name, name_ar, muscle_group, muscle_ar,
                equipment, tracking_type, camera_view, training_location, home_exercise_id, video_url
            ) VALUES (
                ex.exercise_key, ex.name, ex.name_ar, ex.muscle_group, ex.muscle_ar,
                ex.equipment, ex.tracking_type, ex.camera_view, ex.training_location, ex.home_exercise_id, ex.video_url
            );
        END IF;
    END LOOP;
END
$$;

-- ---------------------------------------------------------------------------
-- 3. Recommendation System Tables & Home/Gym Location Support
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.user_preferences (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id TEXT NOT NULL,
    exercise_preferences JSONB DEFAULT '{}'::jsonb,
    preferred_equipment JSONB DEFAULT '{}'::jsonb,
    blocked_exercises JSONB DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ DEFAULT now(),
    updated_at TIMESTAMPTZ DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_user_preferences_user_id
    ON public.user_preferences (user_id);

CREATE TABLE IF NOT EXISTS public.workout_feedback (
    id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    user_id TEXT NOT NULL,
    exercise_id INTEGER NOT NULL,
    exercise_name TEXT,
    body_region TEXT DEFAULT 'upper',
    training_location TEXT DEFAULT 'gym',
    weight_kg DOUBLE PRECISION DEFAULT 0.0,
    reps_completed INTEGER DEFAULT 0,
    rpe DOUBLE PRECISION DEFAULT 7.0,
    difficulty TEXT DEFAULT 'optimal',
    completed BOOLEAN DEFAULT true,
    liked BOOLEAN DEFAULT true,
    pain BOOLEAN DEFAULT false,
    discomfort BOOLEAN DEFAULT false,
    notes TEXT,
    created_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS public.set_progression_logs (
    id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    user_id TEXT NOT NULL,
    exercise_id INTEGER NOT NULL,
    exercise_name TEXT,
    body_region TEXT,
    current_set INTEGER NOT NULL,
    total_sets INTEGER NOT NULL,
    weight_lifted_kg DOUBLE PRECISION NOT NULL,
    reps_completed INTEGER NOT NULL,
    target_reps INTEGER,
    felt_strain_last_two_reps BOOLEAN NOT NULL,
    reached_failure BOOLEAN DEFAULT false,
    recommended_weight_kg DOUBLE PRECISION,
    recommended_reps INTEGER,
    target_rir INTEGER,
    coaching_cue TEXT,
    created_at TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_set_progression_logs_user_id
    ON public.set_progression_logs (user_id);

ALTER TABLE IF EXISTS public.ai_interactions
    ADD COLUMN IF NOT EXISTS user_uuid UUID REFERENCES auth.users(id) ON DELETE CASCADE;

CREATE INDEX IF NOT EXISTS idx_ai_interactions_user_uuid
    ON public.ai_interactions (user_uuid);

-- Add training_location & training_days across profiles, feedback, and plans
ALTER TABLE public.profiles
    ADD COLUMN IF NOT EXISTS training_location TEXT DEFAULT 'gym';
ALTER TABLE public.profiles
    ADD COLUMN IF NOT EXISTS training_days INTEGER DEFAULT 4;

ALTER TABLE public.workout_feedback
    ADD COLUMN IF NOT EXISTS training_location TEXT DEFAULT 'gym';
ALTER TABLE public.workout_plans
    ADD COLUMN IF NOT EXISTS training_location TEXT DEFAULT 'gym';
ALTER TABLE public.generated_plans
    ADD COLUMN IF NOT EXISTS training_location TEXT DEFAULT 'gym';

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'profiles_training_location_check'
          AND conrelid = 'public.profiles'::regclass
    ) THEN
        ALTER TABLE public.profiles
            ADD CONSTRAINT profiles_training_location_check
            CHECK (training_location IN ('gym', 'home'));
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'profiles_training_days_check'
          AND conrelid = 'public.profiles'::regclass
    ) THEN
        ALTER TABLE public.profiles
            ADD CONSTRAINT profiles_training_days_check
            CHECK (training_days BETWEEN 2 AND 6);
    END IF;
END
$$;

CREATE INDEX IF NOT EXISTS idx_workout_feedback_user_id
    ON public.workout_feedback (user_id);
CREATE INDEX IF NOT EXISTS idx_workout_feedback_exercise_id
    ON public.workout_feedback (exercise_id);
CREATE INDEX IF NOT EXISTS idx_workout_feedback_user_location
    ON public.workout_feedback (user_id, training_location, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_generated_plans_user_type
    ON public.generated_plans (user_id, plan_type, created_at DESC);

-- ---------------------------------------------------------------------------
-- 4. Row Level Security (RLS) & Explicit Grants
-- ---------------------------------------------------------------------------
ALTER TABLE public.user_preferences ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.workout_feedback ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.set_progression_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.pose_analysis ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.exercises ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.generated_plans ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.workout_plans ENABLE ROW LEVEL SECURITY;

DO $$
BEGIN
    DROP POLICY IF EXISTS "user_preferences_select_own" ON public.user_preferences;
    DROP POLICY IF EXISTS "user_preferences_insert_own" ON public.user_preferences;
    DROP POLICY IF EXISTS "user_preferences_update_own" ON public.user_preferences;
    DROP POLICY IF EXISTS "user_preferences_delete_own" ON public.user_preferences;

    DROP POLICY IF EXISTS "workout_feedback_select_own" ON public.workout_feedback;
    DROP POLICY IF EXISTS "workout_feedback_insert_own" ON public.workout_feedback;
    DROP POLICY IF EXISTS "workout_feedback_update_own" ON public.workout_feedback;
    DROP POLICY IF EXISTS "workout_feedback_delete_own" ON public.workout_feedback;

    DROP POLICY IF EXISTS "set_progression_logs_select_own" ON public.set_progression_logs;
    DROP POLICY IF EXISTS "set_progression_logs_insert_own" ON public.set_progression_logs;
    DROP POLICY IF EXISTS "set_progression_logs_update_own" ON public.set_progression_logs;
    DROP POLICY IF EXISTS "set_progression_logs_delete_own" ON public.set_progression_logs;
END
$$;

CREATE POLICY "user_preferences_select_own" ON public.user_preferences
    FOR SELECT TO authenticated
    USING ((select auth.uid())::text = user_id);
CREATE POLICY "user_preferences_insert_own" ON public.user_preferences
    FOR INSERT TO authenticated
    WITH CHECK ((select auth.uid())::text = user_id);
CREATE POLICY "user_preferences_update_own" ON public.user_preferences
    FOR UPDATE TO authenticated
    USING ((select auth.uid())::text = user_id)
    WITH CHECK ((select auth.uid())::text = user_id);
CREATE POLICY "user_preferences_delete_own" ON public.user_preferences
    FOR DELETE TO authenticated
    USING ((select auth.uid())::text = user_id);

CREATE POLICY "workout_feedback_select_own" ON public.workout_feedback
    FOR SELECT TO authenticated
    USING ((select auth.uid())::text = user_id);
CREATE POLICY "workout_feedback_insert_own" ON public.workout_feedback
    FOR INSERT TO authenticated
    WITH CHECK ((select auth.uid())::text = user_id);
CREATE POLICY "workout_feedback_update_own" ON public.workout_feedback
    FOR UPDATE TO authenticated
    USING ((select auth.uid())::text = user_id)
    WITH CHECK ((select auth.uid())::text = user_id);
CREATE POLICY "workout_feedback_delete_own" ON public.workout_feedback
    FOR DELETE TO authenticated
    USING ((select auth.uid())::text = user_id);

CREATE POLICY "set_progression_logs_select_own" ON public.set_progression_logs
    FOR SELECT TO authenticated
    USING ((select auth.uid())::text = user_id);
CREATE POLICY "set_progression_logs_insert_own" ON public.set_progression_logs
    FOR INSERT TO authenticated
    WITH CHECK ((select auth.uid())::text = user_id);
CREATE POLICY "set_progression_logs_update_own" ON public.set_progression_logs
    FOR UPDATE TO authenticated
    USING ((select auth.uid())::text = user_id)
    WITH CHECK ((select auth.uid())::text = user_id);
CREATE POLICY "set_progression_logs_delete_own" ON public.set_progression_logs
    FOR DELETE TO authenticated
    USING ((select auth.uid())::text = user_id);

GRANT USAGE ON SCHEMA public TO anon, authenticated;
GRANT SELECT ON public.exercises TO anon, authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON
    public.user_preferences,
    public.workout_feedback,
    public.set_progression_logs,
    public.pose_analysis,
    public.generated_plans,
    public.workout_plans
TO authenticated;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO authenticated;

-- ---------------------------------------------------------------------------
-- Verification Query
-- ---------------------------------------------------------------------------
SELECT exercise_key, name, name_ar, tracking_type, camera_view, training_location, home_exercise_id
FROM public.exercises
WHERE exercise_key IS NOT NULL
ORDER BY home_exercise_id;
