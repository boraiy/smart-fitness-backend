"""Phase 7 Project Health Check Script.

Performs a comprehensive automated verification of:
1. Python environment and runtime version
2. Required third-party dependencies
3. Authoritative dataset files and schemas
4. Machine learning model artifacts and feature specs
5. Application package imports and domain engine factories
6. FastAPI API initialization and route registration
7. Automated test suite files and runner availability

Outputs [PASS] or [FAIL] with diagnostics and suggested actions.
"""

from __future__ import annotations

import importlib
from pathlib import Path
import sys

# Ensure UTF-8 stdout on Windows
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    try:
        reconfig = getattr(sys.stdout, "reconfigure", None)
        if callable(reconfig):
            reconfig(encoding="utf-8", errors="replace")
    except Exception:
        pass

# Ensure project root is in sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


class HealthChecker:
    def __init__(self) -> None:
        self.results: list[tuple[str, bool, str]] = []

    def check(self, component: str, passed: bool, reason: str = "") -> None:
        self.results.append((component, passed, reason))
        status_tag = "[PASS]" if passed else "[FAIL]"
        print(f"{status_tag} {component}")
        if not passed and reason:
            print(f"       Reason: {reason}")

    def run_all_checks(self) -> bool:
        print("=" * 70)
        print("SMART ADAPTIVE GYM & NUTRITION ENGINE — PROJECT HEALTH CHECK")
        print("=" * 70)

        # 1. Python Environment
        py_ver = sys.version_info
        if py_ver >= (3, 10):
            self.check(
                "Python environment",
                True,
                f"Python {py_ver.major}.{py_ver.minor}.{py_ver.micro} is supported (>= 3.10).",
            )
        else:
            self.check(
                "Python environment",
                False,
                f"Python {py_ver.major}.{py_ver.minor}.{py_ver.micro} detected. Expected Python >= 3.10.",
            )

        # 2. Required Packages
        required_pkgs = ["pydantic", "fastapi", "sklearn", "pandas", "numpy", "joblib", "pytest"]
        missing_pkgs = []
        for pkg in required_pkgs:
            try:
                importlib.import_module(pkg)
            except ImportError:
                missing_pkgs.append(pkg)

        if not missing_pkgs:
            self.check("Required dependencies", True, "All required Python libraries installed.")
        else:
            self.check(
                "Required dependencies",
                False,
                f"Missing packages: {missing_pkgs}. Suggested action: pip install -r requirements.txt",
            )

        # 3. Exercise Datasets
        exercise_files = [
            ("exercice_data/upper_body_exercises_database.csv", 81),
            ("exercice_data/lower_body_exercises_database.csv", 54),
            ("exercice_data/warmup_exercises_database.csv", 14),
            ("exercice_data/training_splits_dataset.csv", 42),
        ]
        exercise_ok = True
        exercise_err = ""
        for rel_path, expected_count in exercise_files:
            p = PROJECT_ROOT / rel_path
            if not p.is_file():
                exercise_ok = False
                exercise_err = f"File missing: {rel_path}"
                break

        if exercise_ok:
            try:
                from app.workout_engine import ExerciseDataLoader, SplitDataLoader, WarmupDataLoader

                ex_loader = ExerciseDataLoader()
                sp_loader = SplitDataLoader()
                wu_loader = WarmupDataLoader()
                if (
                    len(ex_loader.upper_exercises) == 81
                    and len(ex_loader.lower_exercises) == 54
                    and len(sp_loader.records) == 42
                    and len(wu_loader.records) == 14
                ):
                    self.check("Exercise datasets", True, "All 4 exercise CSVs validated and intact.")
                else:
                    self.check(
                        "Exercise datasets",
                        False,
                        f"Unexpected row counts: Upper={len(ex_loader.upper_exercises)}, Lower={len(ex_loader.lower_exercises)}, Splits={len(sp_loader.records)}, Warmup={len(wu_loader.records)}",
                    )
            except Exception as err:
                self.check("Exercise datasets", False, str(err))
        else:
            self.check("Exercise datasets", False, exercise_err)

        # 4. Nutrition Dataset
        nutr_path = PROJECT_ROOT / "nutration_data" / "food_database_100_per_serving.csv"
        if nutr_path.is_file():
            try:
                from app.nutrition_engine import FoodDataLoader

                foods = FoodDataLoader.load_dataset(nutr_path)
                if len(foods) == 100:
                    self.check("Nutrition dataset", True, "Authoritative 100-food Egyptian database loaded.")
                else:
                    self.check(
                        "Nutrition dataset",
                        False,
                        f"Expected 100 food items, found {len(foods)}.",
                    )
            except Exception as err:
                self.check("Nutrition dataset", False, str(err))
        else:
            self.check("Nutrition dataset", False, f"File missing: {nutr_path}")

        # 5. ML Progression Model & Artifacts
        model_p = PROJECT_ROOT / "models" / "progression_model.joblib"
        feat_p = PROJECT_ROOT / "models" / "progression_features.json"
        meta_p = PROJECT_ROOT / "models" / "progression_model_metadata.json"

        if model_p.is_file() and feat_p.is_file() and meta_p.is_file():
            try:
                from app.ml_progression import MLProgressionService

                ml_service = MLProgressionService()
                if ml_service.is_model_available:
                    meta_ver = ml_service.metadata.get('model_version', 'v1.0') if ml_service.metadata else 'v1.0'
                    self.check("ML model & artifacts", True, f"Random Forest pipeline active ({meta_ver}).")
                else:
                    self.check("ML model & artifacts", False, "Model files exist but failed to initialize.")
            except Exception as err:
                self.check("ML model & artifacts", False, str(err))
        else:
            self.check("ML model & artifacts", False, "Model artifact files missing in models/ directory.")

        # 6. Domain Engine Imports & RecommendationSystem
        try:
            from app import (
                RecommendationSystem,
                UserAssessmentEngine,
                NutritionEngine,
                WorkoutEngine,
                AdaptiveWorkoutEngine,
                MLProgressionService,
            )

            rec_sys = RecommendationSystem()
            self.check("Application domain engines", True, "All Phase 1-6 domain services initialized.")
        except Exception as err:
            self.check("Application domain engines", False, str(err))

        # 7. API Initialization
        try:
            from app.api import create_app

            fastapi_app = create_app()
            openapi_schema = fastapi_app.openapi()
            registered_paths = list(openapi_schema.get("paths", {}).keys())
            if "/api/v1/recommendation" in registered_paths:
                self.check("API initialization", True, f"FastAPI {fastapi_app.version} initialized with {len(registered_paths)} endpoints registered.")
            else:
                self.check("API initialization", False, "Endpoint /api/v1/recommendation not registered in OpenAPI schema.")
        except Exception as err:
            self.check("API initialization", False, str(err))

        # 8. Test Suite
        test_files = [
            "test_calculators.py",
            "test_nutrition_engine.py",
            "test_workout_engine.py",
            "test_feedback_system.py",
            "test_ml_progression.py",
            "test_recommendation_system.py",
            "test_phase7_validation.py",
        ]
        all_tests_present = True
        missing_tests = []
        for tf in test_files:
            if not (PROJECT_ROOT / "tests" / tf).is_file():
                all_tests_present = False
                missing_tests.append(tf)

        if all_tests_present:
            self.check("Test suite availability", True, f"All {len(test_files)} test suite files present across Phases 1-7.")
        else:
            self.check("Test suite availability", False, f"Missing test files: {missing_tests}")

        # Summary
        print("=" * 70)
        total_checks = len(self.results)
        passed_checks = sum(1 for _, p, _ in self.results if p)
        print(f"HEALTH STATUS: {passed_checks}/{total_checks} CHECKS PASSED")
        print("=" * 70)

        all_ok = passed_checks == total_checks
        if all_ok:
            print("[STATUS: HEALTHY] The system is fully operational and production-ready.")
        else:
            print("[STATUS: UNHEALTHY] Resolve the failed checks above before deploying.")
        return all_ok


if __name__ == "__main__":
    checker = HealthChecker()
    success = checker.run_all_checks()
    sys.exit(0 if success else 1)
