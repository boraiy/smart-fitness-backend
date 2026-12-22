"""Phase 5 Machine Learning Progression Engine.

================================================================================
CRITICAL NOTIFICATION — SYNTHETIC / SIMULATED BENCHMARK
--------------------------------------------------------------------------------
This model is trained on a controlled SYNTHETIC / SIMULATED dataset representing
biomechanical and physiological training relationships. It does NOT represent real
user data. In accordance with clinical and athletic safety mandates, Phase 4
safety rules have absolute priority: pain, discomfort, or safety-blocked exercises
strictly override all machine learning predictions.
================================================================================
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any, Optional
import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score, precision_score, recall_score
from sklearn.model_selection import GroupKFold, cross_val_score, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from app.recommendation.exceptions import (
    InvalidFeatureDataError,
    ModelNotLoadedError,
)
from app.recommendation.schemas import (
    FeatureImportanceItem,
    FeatureImportanceResponse,
    MLMetricsResponse,
    MLModelStatusResponse,
    MLProgressionInput,
    MLTrainingResponse,
    ProgressionAction,
    ProgressionPrediction,
)
from data.synthetic_training_generator import (
    PROGRESSION_CLASSES,
    RANDOM_SEED,
    compute_epley_1rm,
    generate_synthetic_dataset,
    validate_synthetic_dataset,
)

# Relative default paths
DEFAULT_DATASET_PATH = Path("data") / "synthetic_training_data.csv"
DEFAULT_MODEL_PATH = Path("models") / "progression_model.joblib"
DEFAULT_FEATURES_PATH = Path("models") / "progression_features.json"
DEFAULT_METADATA_PATH = Path("models") / "progression_model_metadata.json"
DEFAULT_IMPORTANCE_PATH = Path("data") / "model_feature_importance.csv"

# Model Version
MODEL_VERSION = "rf_progression_v1.0"

# Explicit ML feature taxonomy (Excludes user_id and progression_action to prevent leakage)
CATEGORICAL_FEATURES: list[str] = [
    "sex",
    "fitness_level",
    "goal",
    "body_region",
    "muscle_group",
    "equipment",
    "exercise_type",
    "difficulty",
]

NUMERIC_FEATURES: list[str] = [
    "age",
    "training_days",
    "BMI",
    "exercise_id",
    "is_compound",
    "is_isolation",
    "weight_kg",
    "reps_completed",
    "target_reps",
    "sets_completed",
    "target_sets",
    "rpe",
    "completed",
    "liked",
    "pain",
    "discomfort",
    "previous_weight_kg",
    "previous_reps",
    "previous_rpe",
    "previous_volume",
    "rolling_4_week_volume",
    "rolling_avg_rpe",
    "rolling_avg_weight",
    "rolling_avg_reps",
    "completion_rate",
    "consecutive_successes",
    "consecutive_failures",
    "preference_score",
    "equipment_preference_score",
    "exercise_like_count",
    "exercise_dislike_count",
    "estimated_1rm",
    "previous_estimated_1rm",
    "volume",
    "volume_change_percent",
    "weight_change_percent",
    "reps_change_percent",
    "fatigue_score",
]

ML_FEATURES: list[str] = CATEGORICAL_FEATURES + NUMERIC_FEATURES


def resolve_project_path(rel_path: Path | str) -> Path:
    """Resolve a relative path against workspace project root."""
    p = Path(rel_path)
    if p.is_absolute():
        return p
    root = Path(__file__).resolve().parent.parent.parent
    return root / p


class MLProgressionService:
    """Production service for ML progression training, evaluation, persistence, and inference."""

    def __init__(
        self,
        model_path: Optional[Path | str] = None,
        features_path: Optional[Path | str] = None,
        metadata_path: Optional[Path | str] = None,
        dataset_path: Optional[Path | str] = None,
        auto_load: bool = True,
    ) -> None:
        self.model_path = resolve_project_path(model_path or DEFAULT_MODEL_PATH)
        self.features_path = resolve_project_path(features_path or DEFAULT_FEATURES_PATH)
        self.metadata_path = resolve_project_path(metadata_path or DEFAULT_METADATA_PATH)
        self.dataset_path = resolve_project_path(dataset_path or DEFAULT_DATASET_PATH)

        self.model: Optional[Pipeline] = None
        self.metadata: Optional[dict[str, Any]] = None
        self.features_spec: Optional[dict[str, Any]] = None
        self.feature_importances: list[tuple[str, float]] = []

        if auto_load:
            self.load_model()

    @property
    def is_model_available(self) -> bool:
        """True when the model is loaded or its artifact exists on disk.

        Checking the file avoids loading the ~46 MB joblib artifact just to
        answer a health/status request on a 512 MB instance.
        """
        return self.model is not None or self.model_path.is_file()

    @property
    def is_model_loaded(self) -> bool:
        return self.model is not None

    def ensure_loaded(self) -> bool:
        if self.model is None:
            return self.load_model()
        return True

    def _load_metadata_only(self) -> None:
        if self.metadata is None and self.metadata_path.is_file():
            try:
                with open(self.metadata_path, mode="r", encoding="utf-8") as f:
                    self.metadata = json.load(f)
            except Exception:
                self.metadata = None

    def load_model(self) -> bool:
        """Attempt to load saved model artifacts from disk without crashing if missing."""
        try:
            if not self.model_path.is_file():
                self.model = None
                return False

            self.model = joblib.load(self.model_path)

            if self.metadata_path.is_file():
                with open(self.metadata_path, mode="r", encoding="utf-8") as f:
                    self.metadata = json.load(f)

            if self.features_path.is_file():
                with open(self.features_path, mode="r", encoding="utf-8") as f:
                    self.features_spec = json.load(f)

            # Load feature importance if file exists
            imp_path = resolve_project_path(DEFAULT_IMPORTANCE_PATH)
            if imp_path.is_file():
                imp_df = pd.read_csv(imp_path)
                self.feature_importances = list(zip(imp_df["feature"], imp_df["importance"]))

            return True
        except Exception:
            # Fallback gracefully if model file is corrupted
            self.model = None
            return False

    def train_model(
        self,
        dataset_path: Optional[Path | str] = None,
        force_regenerate: bool = False,
        random_state: int = RANDOM_SEED,
    ) -> MLTrainingResponse:
        """Execute end-to-end training pipeline: generate/load data, split by user, train RF, evaluate, persist.

        Parameters
        ----------
        dataset_path : Optional[Path | str]
            CSV path to training dataset.
        force_regenerate : bool
            If True, regenerates synthetic dataset even if file exists.
        random_state : int
            Reproducible random seed.

        Returns
        -------
        MLTrainingResponse
            Summary of dataset size, user splits, and evaluation metrics.
        """
        data_file = resolve_project_path(dataset_path or self.dataset_path)
        data_file.parent.mkdir(parents=True, exist_ok=True)

        # 1. Dataset Loading or Generation
        if force_regenerate or not data_file.is_file():
            df = generate_synthetic_dataset(num_users=600, target_records=25000, seed=random_state)
            validate_synthetic_dataset(df)
            df.to_csv(data_file, index=False)
        else:
            df = pd.read_csv(data_file)
            validate_synthetic_dataset(df)

        # 2. Strict User-Level Train/Test Split (Prevent Data Leakage)
        unique_users = np.array(df["user_id"].unique())
        train_users, test_users = train_test_split(
            unique_users, test_size=0.20, random_state=random_state
        )

        train_mask = df["user_id"].isin(train_users)
        test_mask = df["user_id"].isin(test_users)

        train_df = df[train_mask].copy()
        test_df = df[test_mask].copy()

        # Audit: verify zero user overlap
        assert set(train_df["user_id"]).isdisjoint(set(test_df["user_id"])), (
            "Data leakage error: Users overlap between training and testing sets!"
        )

        X_train = train_df[ML_FEATURES]
        y_train = train_df["progression_action"]
        X_test = test_df[ML_FEATURES]
        y_test = test_df["progression_action"]

        # 3. Baseline Model (Most Frequent Class)
        baseline = DummyClassifier(strategy="most_frequent")
        baseline.fit(X_train, y_train)
        baseline_preds = baseline.predict(X_test)
        baseline_acc = float(accuracy_score(y_test, baseline_preds))
        baseline_metrics = {
            "baseline_strategy": "most_frequent",
            "accuracy": round(baseline_acc, 4),
        }

        # 4. Pipeline Construction
        preprocessor = ColumnTransformer(
            transformers=[
                ("num", StandardScaler(), NUMERIC_FEATURES),
                (
                    "cat",
                    OneHotEncoder(handle_unknown="ignore", sparse_output=False),
                    CATEGORICAL_FEATURES,
                ),
            ]
        )

        rf = RandomForestClassifier(
            n_estimators=200,
            random_state=random_state,
            class_weight="balanced",
            n_jobs=-1,
        )

        pipeline = Pipeline([("preprocessor", preprocessor), ("classifier", rf)])

        # 5. User-Grouped Cross-Validation on Training Users
        gkf = GroupKFold(n_splits=5)
        cv_scores = cross_val_score(
            pipeline,
            X_train,
            y_train,
            groups=train_df["user_id"],
            cv=gkf,
            scoring="accuracy",
            n_jobs=-1,
        )
        cv_results = {
            "mean_accuracy": round(float(cv_scores.mean()), 4),
            "std": round(float(cv_scores.std()), 4),
            "fold_scores": [round(float(s), 4) for s in cv_scores],
        }

        # 6. Fit Final Model on All Training Data
        pipeline.fit(X_train, y_train)

        # 7. Evaluate on Held-Out Test Users
        test_preds = pipeline.predict(X_test)

        test_acc = float(accuracy_score(y_test, test_preds))
        test_prec = float(precision_score(y_test, test_preds, average="weighted", zero_division=0))
        test_rec = float(recall_score(y_test, test_preds, average="weighted", zero_division=0))
        test_f1 = float(f1_score(y_test, test_preds, average="weighted", zero_division=0))

        report = classification_report(y_test, test_preds, output_dict=True, zero_division=0)
        c_matrix = confusion_matrix(y_test, test_preds, labels=PROGRESSION_CLASSES).tolist()

        metrics = {
            "accuracy": round(test_acc, 4),
            "precision": round(test_prec, 4),
            "recall": round(test_rec, 4),
            "f1": round(test_f1, 4),
            "classification_report": report,
            "confusion_matrix": c_matrix,
            "classes": PROGRESSION_CLASSES,
        }

        # 8. Extract Feature Importances
        preprocessor_fitted = pipeline.named_steps["preprocessor"]
        cat_encoder = preprocessor_fitted.named_transformers_["cat"]
        cat_feat_names = cat_encoder.get_feature_names_out(CATEGORICAL_FEATURES).tolist()
        all_feat_names = NUMERIC_FEATURES + cat_feat_names

        rf_fitted = pipeline.named_steps["classifier"]
        raw_importances = rf_fitted.feature_importances_

        imp_list = sorted(
            zip(all_feat_names, [round(float(v), 5) for v in raw_importances]),
            key=lambda x: x[1],
            reverse=True,
        )
        self.feature_importances = imp_list

        # Save feature importance CSV
        imp_path = resolve_project_path(DEFAULT_IMPORTANCE_PATH)
        imp_path.parent.mkdir(parents=True, exist_ok=True)
        imp_df = pd.DataFrame(imp_list, columns=["feature", "importance"])
        imp_df.to_csv(imp_path, index=False)

        # 9. Model Artifacts Persistence
        self.model_path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(pipeline, self.model_path)

        features_spec = {
            "all_features": ML_FEATURES,
            "categorical_features": CATEGORICAL_FEATURES,
            "numeric_features": NUMERIC_FEATURES,
            "classes": PROGRESSION_CLASSES,
        }
        with open(self.features_path, mode="w", encoding="utf-8") as f:
            json.dump(features_spec, f, indent=2)

        import sklearn
        metadata = {
            "model_type": "RandomForestClassifier",
            "model_version": MODEL_VERSION,
            "trained_at": datetime.now(timezone.utc).isoformat(),
            "dataset_size": len(df),
            "number_of_users": len(unique_users),
            "train_user_count": len(train_users),
            "test_user_count": len(test_users),
            "train_rows": len(train_df),
            "test_rows": len(test_df),
            "feature_count": len(ML_FEATURES),
            "class_names": PROGRESSION_CLASSES,
            "random_seed": random_state,
            "hyperparameters": {
                "n_estimators": 200,
                "class_weight": "balanced",
                "random_state": random_state,
            },
            "evaluation_metrics": metrics,
            "baseline_metrics": baseline_metrics,
            "cross_validation": cv_results,
            "sklearn_version": getattr(sklearn, "__version__", "unknown"),
        }
        with open(self.metadata_path, mode="w", encoding="utf-8") as f:
            json.dump(metadata, f, indent=2)

        self.model = pipeline
        self.metadata = metadata
        self.features_spec = features_spec

        return MLTrainingResponse(
            status="success",
            dataset_size=len(df),
            users=len(unique_users),
            train_users=len(train_users),
            test_users=len(test_users),
            metrics=metrics,
            baseline_metrics=baseline_metrics,
            model_path=str(self.model_path),
        )

    def predict(
        self,
        input_data: MLProgressionInput | dict[str, Any],
    ) -> ProgressionPrediction:
        """Generate a progression action recommendation with safety override and rule fallback.

        Parameters
        ----------
        input_data : MLProgressionInput | dict[str, Any]
            Exercise session performance and user characteristics.

        Returns
        -------
        ProgressionPrediction
            Predicted action, confidence, probability distribution, safety status, and explanation.
        """
        if isinstance(input_data, MLProgressionInput):
            data = input_data.model_dump()
        elif isinstance(input_data, dict):
            data = dict(input_data)
        else:
            raise InvalidFeatureDataError(f"Unsupported input type for prediction: {type(input_data)}")

        self.ensure_loaded()
        # 1. Authoritative Safety Check (Phase 4 Priority)
        # Pain, discomfort, or safety-blocked exercises must NEVER trigger load or rep progression.
        pain = bool(data.get("pain", False))
        discomfort = bool(data.get("discomfort", False))
        is_blocked = bool(data.get("is_blocked", False))

        if pain or discomfort or is_blocked:
            override_reason = (
                "Safety rules from Phase 4 override the machine-learning prediction. "
                "User reported pain/discomfort or exercise is currently safety-blocked. "
                "Progression is halted to protect joint and tissue integrity."
            )
            return ProgressionPrediction(
                action="DELOAD",
                confidence=1.0,
                probabilities={
                    "DELOAD": 1.0,
                    "MAINTAIN": 0.0,
                    "INCREASE_LOAD": 0.0,
                    "INCREASE_REPS": 0.0,
                },
                model_version=self.metadata.get("model_version", MODEL_VERSION) if self.metadata else "safety_override",
                safety_override=True,
                explanation=override_reason,
            )

        # 2. Impute and derive calculated fields if omitted in input
        reps_completed = int(data.get("reps_completed", 0))
        weight_kg = float(data.get("weight_kg", 0.0))
        target_reps = int(data.get("target_reps", 10))
        target_sets = int(data.get("target_sets", 3))
        sets_completed = int(data.get("sets_completed", target_sets))
        completed = bool(data.get("completed", True))
        rpe = float(data.get("rpe", 7.5))
        is_compound = int(data.get("is_compound", 0))

        # Epley 1RM scientific calculation
        if data.get("estimated_1rm") is None:
            data["estimated_1rm"] = compute_epley_1rm(weight_kg, reps_completed)

        prev_w = data.get("previous_weight_kg")
        if prev_w is None:
            data["previous_weight_kg"] = weight_kg
            prev_w = weight_kg
        else:
            prev_w = float(prev_w)

        prev_r = data.get("previous_reps")
        if prev_r is None:
            data["previous_reps"] = target_reps
            prev_r = target_reps
        else:
            prev_r = int(prev_r)

        if data.get("previous_estimated_1rm") is None:
            data["previous_estimated_1rm"] = compute_epley_1rm(prev_w, prev_r)

        vol = data.get("volume")
        if vol is None:
            vol = round(weight_kg * reps_completed * sets_completed, 2)
            data["volume"] = vol
        else:
            vol = float(vol)

        prev_vol = data.get("previous_volume")
        if prev_vol is None:
            prev_vol = round(prev_w * prev_r * target_sets, 2)
            data["previous_volume"] = prev_vol
        else:
            prev_vol = float(prev_vol)

        if data.get("volume_change_percent") is None:
            data["volume_change_percent"] = (
                round(((vol - prev_vol) / prev_vol) * 100.0, 2) if prev_vol > 0 else 0.0
            )
        if data.get("weight_change_percent") is None:
            data["weight_change_percent"] = (
                round(((weight_kg - prev_w) / prev_w) * 100.0, 2) if prev_w > 0 else 0.0
            )
        if data.get("reps_change_percent") is None:
            data["reps_change_percent"] = (
                round(((reps_completed - prev_r) / prev_r) * 100.0, 2) if prev_r > 0 else 0.0
            )

        if data.get("fatigue_score") is None:
            data["fatigue_score"] = round(
                float(np.clip(rpe * 0.7 + (2.5 if not completed else 0.0), 1.0, 10.0)), 2
            )

        if data.get("previous_rpe") is None:
            data["previous_rpe"] = rpe
        if data.get("rolling_4_week_volume") is None:
            data["rolling_4_week_volume"] = round(vol * 4.0, 2)
        if data.get("rolling_avg_rpe") is None:
            data["rolling_avg_rpe"] = rpe
        if data.get("rolling_avg_weight") is None:
            data["rolling_avg_weight"] = weight_kg
        if data.get("rolling_avg_reps") is None:
            data["rolling_avg_reps"] = float(reps_completed)
        if data.get("completion_rate") is None:
            data["completion_rate"] = 1.0 if completed else 0.5
        if data.get("consecutive_successes") is None:
            data["consecutive_successes"] = 2 if completed else 0
        if data.get("consecutive_failures") is None:
            data["consecutive_failures"] = 0 if completed else 1
        if data.get("preference_score") is None:
            data["preference_score"] = 10.0
        if data.get("equipment_preference_score") is None:
            data["equipment_preference_score"] = 0.0
        if data.get("exercise_like_count") is None:
            data["exercise_like_count"] = 3
        if data.get("exercise_dislike_count") is None:
            data["exercise_dislike_count"] = 0

        # 3. Model Availability Check -> Deterministic Fallback if model not loaded
        if not self.is_model_available or self.model is None:
            return self._rule_based_fallback(data)

        model = self.model

        # 4. Feature Extraction & Validation
        try:
            # Prepare single-row DataFrame with ML_FEATURES in expected order
            row_dict = {col: data[col] for col in ML_FEATURES}
            X_df = pd.DataFrame([row_dict])
        except KeyError as err:
            # If required feature missing, use rule-based fallback rather than crashing
            return self._rule_based_fallback(data, note=f"Missing feature: {err}")

        # 5. ML Model Inference
        try:
            proba = model.predict_proba(X_df)[0]
            classes = list(model.classes_)
            prob_dict = {c: round(float(p), 4) for c, p in zip(classes, proba)}

            # Ensure all 4 classes present in probability map
            for c in PROGRESSION_CLASSES:
                if c not in prob_dict:
                    prob_dict[c] = 0.0

            best_idx = int(np.argmax(proba))
            predicted_action: ProgressionAction = classes[best_idx]
            confidence = round(float(proba[best_idx]), 4)

            # Generate physiological explanation
            explanation = self._generate_explanation(
                action=predicted_action,
                confidence=confidence,
                rpe=rpe,
                completed=completed,
                reps_completed=reps_completed,
                target_reps=target_reps,
                is_compound=bool(is_compound),
            )

            version = self.metadata.get("model_version", MODEL_VERSION) if self.metadata else MODEL_VERSION

            return ProgressionPrediction(
                action=predicted_action,
                confidence=confidence,
                probabilities=prob_dict,
                model_version=version,
                safety_override=False,
                explanation=explanation,
            )
        except Exception as err:
            # Graceful fallback on unexpected model pipeline error
            return self._rule_based_fallback(data, note=f"Inference error ({err})")

    def _rule_based_fallback(
        self,
        data: dict[str, Any],
        note: Optional[str] = None,
    ) -> ProgressionPrediction:
        """Deterministic physiological rule-based fallback when ML model is unavailable."""
        completed = bool(data.get("completed", True))
        rpe = float(data.get("rpe", 7.5))
        reps_completed = int(data.get("reps_completed", 10))
        target_reps = int(data.get("target_reps", 10))
        is_compound = bool(data.get("is_compound", 0))
        fatigue_score = float(data.get("fatigue_score", 5.0))
        consecutive_failures = int(data.get("consecutive_failures", 0))
        consecutive_successes = int(data.get("consecutive_successes", 1))

        if not completed or rpe >= 9.0 or fatigue_score >= 8.0 or consecutive_failures >= 2:
            action: ProgressionAction = "DELOAD"
            confidence = 0.85
            probs = {"DELOAD": 0.85, "MAINTAIN": 0.10, "INCREASE_REPS": 0.03, "INCREASE_LOAD": 0.02}
            reason = "High fatigue, failed completion, or elevated RPE indicates recovery need."
        elif completed and rpe <= 7.0 and reps_completed >= target_reps and consecutive_successes >= 2:
            if reps_completed >= target_reps + 2 or is_compound:
                action = "INCREASE_LOAD"
                confidence = 0.82
                probs = {"INCREASE_LOAD": 0.82, "INCREASE_REPS": 0.12, "MAINTAIN": 0.04, "DELOAD": 0.02}
                reason = "Target reps achieved comfortably at low RPE; load progression recommended."
            else:
                action = "INCREASE_REPS"
                confidence = 0.80
                probs = {"INCREASE_REPS": 0.80, "INCREASE_LOAD": 0.12, "MAINTAIN": 0.06, "DELOAD": 0.02}
                reason = "Target reps completed with low RPE; repetition progression recommended."
        elif completed and rpe <= 8.0 and reps_completed >= target_reps:
            action = "INCREASE_REPS"
            confidence = 0.75
            probs = {"INCREASE_REPS": 0.75, "INCREASE_LOAD": 0.08, "MAINTAIN": 0.14, "DELOAD": 0.03}
            reason = "Performance stable with moderate RPE; ready for repetition increment."
        else:
            action = "MAINTAIN"
            confidence = 0.72
            probs = {"MAINTAIN": 0.72, "INCREASE_REPS": 0.15, "INCREASE_LOAD": 0.05, "DELOAD": 0.08}
            reason = "Stable performance within target parameters; load and volume maintained."

        full_explanation = f"Deterministic rule-based fallback applied ({reason})"
        if note:
            full_explanation += f" [Note: {note}]"

        return ProgressionPrediction(
            action=action,
            confidence=confidence,
            probabilities=probs,
            model_version="deterministic_rule_fallback_v1",
            safety_override=False,
            explanation=full_explanation,
        )

    def _generate_explanation(
        self,
        action: ProgressionAction,
        confidence: float,
        rpe: float,
        completed: bool,
        reps_completed: int,
        target_reps: int,
        is_compound: bool,
    ) -> str:
        """Generate human-readable physiological rationale for the model recommendation."""
        conf_pct = f"{confidence * 100:.1f}%"
        if action == "INCREASE_LOAD":
            return (
                f"Machine learning model recommends INCREASING LOAD ({conf_pct} confidence). "
                f"Completed {reps_completed}/{target_reps} reps comfortably at RPE {rpe:.1f}, "
                f"demonstrating reserve capacity suited for resistance progression."
            )
        elif action == "INCREASE_REPS":
            return (
                f"Machine learning model recommends INCREASING REPETITIONS ({conf_pct} confidence). "
                f"Target reps ({target_reps}) successfully completed with manageable RPE {rpe:.1f}. "
                f"Consolidating volume by increasing reps before advancing load."
            )
        elif action == "MAINTAIN":
            return (
                f"Machine learning model recommends MAINTAINING CURRENT LOAD AND REPS ({conf_pct} confidence). "
                f"Current execution at RPE {rpe:.1f} indicates an optimal training stimulus; "
                f"adaptation is ongoing."
            )
        else:
            return (
                f"Machine learning model recommends a DELOAD ({conf_pct} confidence). "
                f"Elevated exertion (RPE {rpe:.1f}) or high accumulated fatigue indicates "
                f"that a planned volume or intensity reduction is necessary for physiological recovery."
            )

    def get_model_status(self) -> MLModelStatusResponse:
        """Return model metadata, availability, and training summary."""
        self._load_metadata_only()
        if not self.is_model_available or not self.metadata:
            return MLModelStatusResponse(
                model_available=False,
                model_version=None,
                trained_at=None,
                dataset_size=None,
                feature_count=None,
                classes=PROGRESSION_CLASSES,
                metrics=None,
            )

        return MLModelStatusResponse(
            model_available=True,
            model_version=self.metadata.get("model_version", MODEL_VERSION),
            trained_at=self.metadata.get("trained_at"),
            dataset_size=self.metadata.get("dataset_size"),
            feature_count=self.metadata.get("feature_count"),
            classes=self.metadata.get("class_names", PROGRESSION_CLASSES),
            metrics=self.metadata.get("evaluation_metrics"),
        )

    def get_metrics(self) -> MLMetricsResponse:
        """Return held-out test evaluation metrics, confusion matrix, and per-class reports."""
        self._load_metadata_only()
        if not self.metadata or "evaluation_metrics" not in self.metadata:
            raise ModelNotLoadedError("Model metadata or evaluation metrics not loaded. Train model first.")

        m = self.metadata["evaluation_metrics"]
        bm = self.metadata.get("baseline_metrics", {})
        cv = self.metadata.get("cross_validation")

        return MLMetricsResponse(
            accuracy=m["accuracy"],
            precision=m["precision"],
            recall=m["recall"],
            f1=m["f1"],
            confusion_matrix=m["confusion_matrix"],
            baseline_metrics=bm,
            per_class_metrics=m.get("classification_report", {}),
            cross_validation=cv,
        )

    def get_feature_importances(self, top_n: int = 20) -> FeatureImportanceResponse:
        """Return top features ranked by Gini importance."""
        if not self.feature_importances:
            imp_path = resolve_project_path(DEFAULT_IMPORTANCE_PATH)
            if imp_path.is_file():
                imp_df = pd.read_csv(imp_path)
                self.feature_importances = list(zip(imp_df["feature"], imp_df["importance"]))
            else:
                raise ModelNotLoadedError("Feature importances not available. Train model first.")

        top_items = [
            FeatureImportanceItem(feature=f, importance=round(imp, 5))
            for f, imp in self.feature_importances[:top_n]
        ]
        return FeatureImportanceResponse(
            total_features=len(self.feature_importances),
            features=top_items,
        )


# Backwards-compatible aliases (router/API surface names)
MLProgressionService.train = MLProgressionService.train_model  # type: ignore[attr-defined]
MLProgressionService.get_feature_importance = MLProgressionService.get_feature_importances  # type: ignore[attr-defined]
