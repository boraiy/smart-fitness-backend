-- ============================================================================
-- Smart Fitness - secure RLS migration
-- Run after supabase_schema.sql (or on an existing deployment).
--
-- IMPORTANT: This file ENABLES RLS.  It does not disable security policies.
-- The FastAPI backend uses the server/secret key and is not blocked by RLS;
-- the policies below control anon/authenticated client access.
-- ============================================================================

-- ---------------------------------------------------------------------------
-- 1. Enable RLS on every application table.
-- ---------------------------------------------------------------------------
ALTER TABLE public.users ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.medical_conditions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.exercises ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.foods ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.workouts ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.workout_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.pose_analysis ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.workout_plans ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.plan_details ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.nutrition_plans ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.generated_plans ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.ai_interactions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.recommendation_history ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.user_medical_history ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.food_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.weight_logs ENABLE ROW LEVEL SECURITY;

-- ---------------------------------------------------------------------------
-- 2. Remove every old policy on these tables (including permissive legacy
--    policies) so only the secure rules below remain.
-- ---------------------------------------------------------------------------
DO $$
DECLARE
    policy_row RECORD;
BEGIN
    FOR policy_row IN
        SELECT schemaname, tablename, policyname
        FROM pg_policies
        WHERE schemaname = 'public'
          AND tablename IN (
              'users', 'profiles', 'medical_conditions', 'exercises', 'foods',
              'workouts', 'workout_logs', 'pose_analysis', 'workout_plans',
              'plan_details', 'nutrition_plans', 'generated_plans',
              'ai_interactions', 'recommendation_history',
              'user_medical_history', 'food_logs', 'weight_logs'
          )
    LOOP
        EXECUTE format(
            'DROP POLICY IF EXISTS %I ON %I.%I',
            policy_row.policyname, policy_row.schemaname, policy_row.tablename
        );
    END LOOP;
END
$$;

-- ---------------------------------------------------------------------------
-- 3. Map Supabase Auth email -> legacy integer users.id.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.current_app_user_id()
RETURNS INTEGER
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public
AS $$
    SELECT u.id
    FROM public.users u
    WHERE lower(u.email) = lower(COALESCE(auth.jwt() ->> 'email', ''))
    LIMIT 1;
$$;

REVOKE ALL ON FUNCTION public.current_app_user_id() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.current_app_user_id() TO authenticated;

-- ---------------------------------------------------------------------------
-- 4. UUID-owned tables: rows belong to auth.uid().
-- ---------------------------------------------------------------------------
CREATE POLICY "profiles_select_own" ON public.profiles
    FOR SELECT TO authenticated USING (auth.uid() = id);
CREATE POLICY "profiles_insert_own" ON public.profiles
    FOR INSERT TO authenticated WITH CHECK (auth.uid() = id);
CREATE POLICY "profiles_update_own" ON public.profiles
    FOR UPDATE TO authenticated USING (auth.uid() = id) WITH CHECK (auth.uid() = id);
CREATE POLICY "profiles_delete_own" ON public.profiles
    FOR DELETE TO authenticated USING (auth.uid() = id);

DO $$
DECLARE
    table_name TEXT;
BEGIN
    FOREACH table_name IN ARRAY ARRAY['workouts', 'generated_plans', 'weight_logs']
    LOOP
        EXECUTE format(
            'CREATE POLICY %I ON public.%I FOR SELECT TO authenticated USING (auth.uid() = user_id)',
            table_name || '_select_own', table_name
        );
        EXECUTE format(
            'CREATE POLICY %I ON public.%I FOR INSERT TO authenticated WITH CHECK (auth.uid() = user_id)',
            table_name || '_insert_own', table_name
        );
        EXECUTE format(
            'CREATE POLICY %I ON public.%I FOR UPDATE TO authenticated USING (auth.uid() = user_id) WITH CHECK (auth.uid() = user_id)',
            table_name || '_update_own', table_name
        );
        EXECUTE format(
            'CREATE POLICY %I ON public.%I FOR DELETE TO authenticated USING (auth.uid() = user_id)',
            table_name || '_delete_own', table_name
        );
    END LOOP;
END
$$;

-- ---------------------------------------------------------------------------
-- 5. Legacy integer-owned tables: rows belong to the mapped users row.
-- ---------------------------------------------------------------------------
CREATE POLICY "users_select_own" ON public.users
    FOR SELECT TO authenticated
    USING (id = public.current_app_user_id());
CREATE POLICY "users_update_own" ON public.users
    FOR UPDATE TO authenticated
    USING (id = public.current_app_user_id())
    WITH CHECK (id = public.current_app_user_id());

DO $$
DECLARE
    table_name TEXT;
BEGIN
    FOREACH table_name IN ARRAY ARRAY[
        'workout_logs', 'pose_analysis', 'workout_plans', 'nutrition_plans',
        'ai_interactions', 'recommendation_history', 'user_medical_history',
        'food_logs'
    ]
    LOOP
        EXECUTE format(
            'CREATE POLICY %I ON public.%I FOR SELECT TO authenticated USING (user_id = public.current_app_user_id())',
            table_name || '_select_own', table_name
        );
        EXECUTE format(
            'CREATE POLICY %I ON public.%I FOR INSERT TO authenticated WITH CHECK (user_id = public.current_app_user_id())',
            table_name || '_insert_own', table_name
        );
        EXECUTE format(
            'CREATE POLICY %I ON public.%I FOR UPDATE TO authenticated USING (user_id = public.current_app_user_id()) WITH CHECK (user_id = public.current_app_user_id())',
            table_name || '_update_own', table_name
        );
        EXECUTE format(
            'CREATE POLICY %I ON public.%I FOR DELETE TO authenticated USING (user_id = public.current_app_user_id())',
            table_name || '_delete_own', table_name
        );
    END LOOP;
END
$$;

-- ---------------------------------------------------------------------------
-- 6. Plan details inherit ownership from their parent plan.
-- ---------------------------------------------------------------------------
CREATE POLICY "plan_details_select_own" ON public.plan_details
    FOR SELECT TO authenticated
    USING (EXISTS (
        SELECT 1 FROM public.workout_plans wp
        WHERE wp.id = plan_details.plan_id
          AND wp.user_id = public.current_app_user_id()
    ));
CREATE POLICY "plan_details_insert_own" ON public.plan_details
    FOR INSERT TO authenticated
    WITH CHECK (EXISTS (
        SELECT 1 FROM public.workout_plans wp
        WHERE wp.id = plan_details.plan_id
          AND wp.user_id = public.current_app_user_id()
    ));
CREATE POLICY "plan_details_update_own" ON public.plan_details
    FOR UPDATE TO authenticated
    USING (EXISTS (
        SELECT 1 FROM public.workout_plans wp
        WHERE wp.id = plan_details.plan_id
          AND wp.user_id = public.current_app_user_id()
    ))
    WITH CHECK (EXISTS (
        SELECT 1 FROM public.workout_plans wp
        WHERE wp.id = plan_details.plan_id
          AND wp.user_id = public.current_app_user_id()
    ));
CREATE POLICY "plan_details_delete_own" ON public.plan_details
    FOR DELETE TO authenticated
    USING (EXISTS (
        SELECT 1 FROM public.workout_plans wp
        WHERE wp.id = plan_details.plan_id
          AND wp.user_id = public.current_app_user_id()
    ));

-- ---------------------------------------------------------------------------
-- 7. Reference tables: public read, server-only writes.
-- ---------------------------------------------------------------------------
CREATE POLICY "exercises_read_all" ON public.exercises
    FOR SELECT TO anon, authenticated USING (true);
CREATE POLICY "foods_read_all" ON public.foods
    FOR SELECT TO anon, authenticated USING (true);
CREATE POLICY "medical_conditions_read_all" ON public.medical_conditions
    FOR SELECT TO anon, authenticated USING (true);

-- ---------------------------------------------------------------------------
-- 8. Table privileges required for the policies to take effect.
-- ---------------------------------------------------------------------------
GRANT USAGE ON SCHEMA public TO anon, authenticated;
GRANT SELECT ON public.exercises, public.foods, public.medical_conditions TO anon, authenticated;

GRANT SELECT, INSERT, UPDATE, DELETE ON
    public.profiles,
    public.workouts,
    public.workout_logs,
    public.pose_analysis,
    public.workout_plans,
    public.plan_details,
    public.nutrition_plans,
    public.generated_plans,
    public.ai_interactions,
    public.recommendation_history,
    public.user_medical_history,
    public.food_logs,
    public.weight_logs
TO authenticated;

GRANT SELECT, UPDATE ON public.users TO authenticated;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO authenticated;

-- Verification: every row must show rowsecurity = true.
SELECT tablename, rowsecurity
FROM pg_tables
WHERE schemaname = 'public'
ORDER BY tablename;
