from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = (ROOT / "supabase_schema.sql").read_text(encoding="utf-8")
RLS = (ROOT / "supabase_fix_rls.sql").read_text(encoding="utf-8")

APPLICATION_TABLES = [
    "users",
    "profiles",
    "medical_conditions",
    "exercises",
    "foods",
    "workouts",
    "workout_logs",
    "pose_analysis",
    "workout_plans",
    "plan_details",
    "nutrition_plans",
    "generated_plans",
    "ai_interactions",
    "recommendation_history",
    "user_medical_history",
    "food_logs",
    "weight_logs",
]


class RlsMigrationTests(unittest.TestCase):
    def test_rls_is_enabled_everywhere_and_never_disabled(self) -> None:
        for name, sql in (("schema", SCHEMA), ("rls migration", RLS)):
            upper = sql.upper()
            self.assertNotIn("DISABLE ROW LEVEL SECURITY", upper, name)
            for table in APPLICATION_TABLES:
                self.assertIn(
                    f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY;",
                    sql,
                    f"{name} does not enable RLS on {table}",
                )

    def test_app_tables_have_ownership_policies(self) -> None:
        combined = SCHEMA + "\n" + RLS
        for table in (
            "profiles",
            "workouts",
            "workout_logs",
            "pose_analysis",
            "nutrition_plans",
            "generated_plans",
            "ai_interactions",
            "food_logs",
            "weight_logs",
        ):
            prefix = re.sub(r"[^a-z_]", "", table)
            self.assertRegex(
                combined,
                rf'"{prefix}_(select|insert)_own"',
                f"missing ownership policy for {table}",
            )

        self.assertIn("auth.uid() = id", combined)
        self.assertIn("auth.uid() = user_id", combined)
        self.assertIn("current_app_user_id()", combined)
        self.assertIn("FOR INSERT TO authenticated WITH CHECK", combined)

    def test_public_read_is_limited_to_reference_tables(self) -> None:
        for name, sql in (("schema", SCHEMA), ("rls migration", RLS)):
            self.assertEqual(
                sql.count("USING (true)"),
                3,
                f"{name} grants unexpected public row visibility",
            )
            for table in ("exercises", "foods", "medical_conditions"):
                self.assertRegex(
                    sql,
                    rf'"{table}_read_all" ON public\.{table}\s+FOR SELECT TO anon, authenticated USING \(true\)',
                )

    def test_no_broad_grants_or_legacy_permissive_policies(self) -> None:
        for name, sql in (("schema", SCHEMA), ("rls migration", RLS)):
            upper = sql.upper()
            self.assertNotIn("GRANT ALL", upper, name)
            self.assertNotIn("TO ANON USING", upper, name)
            self.assertNotIn("ALLOW ALL", upper, name)
            self.assertNotIn("DISABLE ROW LEVEL SECURITY", upper, name)

    def test_server_keys_are_not_part_of_client_policies(self) -> None:
        upper = (SCHEMA + RLS).upper()
        self.assertNotIn("SERVICE_ROLE", upper)
        self.assertIn("SERVER/SECRET KEY", upper)


class SchemaMigrationTests(unittest.TestCase):
    def test_pose_analysis_landmark_columns_exist_in_migration(self) -> None:
        for column in (
            "session_id",
            "source",
            "source_filename",
            "landmarks",
            "connections",
            "angles",
            "evaluations",
            "orientation",
            "active_side",
            "reps",
            "form_score",
            "duration_seconds",
            "created_at",
        ):
            self.assertIn(
                f"ALTER TABLE public.pose_analysis ADD COLUMN IF NOT EXISTS {column}",
                SCHEMA,
            )

    def test_generated_plans_uses_integer_version_and_jsonb(self) -> None:
        self.assertRegex(SCHEMA, r"version\s+INTEGER\s+DEFAULT\s+1")
        self.assertRegex(SCHEMA, r"response_json\s+JSONB")

    def test_profiles_id_links_to_supabase_auth_user(self) -> None:
        self.assertIn("profiles_id_fkey", SCHEMA)
        self.assertIn("REFERENCES auth.users(id)", SCHEMA)
        self.assertIn("LEFT JOIN auth.users u ON u.id = p.id", SCHEMA)

    def test_schema_is_idempotent(self) -> None:
        for statement in (
            "CREATE TABLE IF NOT EXISTS",
            "ADD COLUMN IF NOT EXISTS",
            "CREATE INDEX IF NOT EXISTS",
            "CREATE OR REPLACE FUNCTION",
        ):
            self.assertIn(statement, SCHEMA)

    def test_rls_migration_documents_manual_execution(self) -> None:
        self.assertIn("Run in Supabase", SCHEMA)
        self.assertIn("ENABLES RLS", RLS)
        self.assertIn("server/secret key", RLS)


if __name__ == "__main__":
    unittest.main()
