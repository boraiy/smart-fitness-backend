"""RAG (Retrieval-Augmented Generation) Knowledge Base for Gym & Nutrition.

Loads, indexes, and semantically queries authoritative datasets:
- nutration_data/food_database_100_per_serving.csv (Egyptian authentic foods)
- exercice_data/upper_body_exercises_database.csv
- exercice_data/lower_body_exercises_database.csv
- exercice_data/warmup_exercises_database.csv
- exercice_data/training_splits_dataset.csv
"""

from __future__ import annotations

import csv
import logging
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)


def normalize_arabic(text: str) -> str:
    """Normalize Arabic text for robust search matching."""
    if not text:
        return ""
    text = text.strip().lower()
    # Remove punctuation marks and symbols
    text = re.sub(r"[^\w\s\u0621-\u064A]", " ", text)
    # Remove tashkeel (diacritics)
    text = re.sub(r"[\u064B-\u065F\u0670]", "", text)
    # Normalize alef variants
    text = re.sub(r"[إأآا]", "ا", text)
    # Normalize yeh / alef maksura
    text = re.sub(r"[ىي]", "ي", text)
    # Normalize teh marbuta / heh
    text = re.sub(r"[ةه]", "ه", text)
    # Remove multiple spaces
    text = re.sub(r"\s+", " ", text)
    return text


def strip_arabic_prefixes(token: str) -> str:
    """Strip common Arabic prefixes (ال, وال, فال, بال, كال, لل, ولل) to match root words."""
    cleaned = re.sub(r"^(?:لل|ولل|وال|فال|بال|كال|ال|و)", "", token)
    return cleaned if len(cleaned) >= 2 else token


class KnowledgeBaseRAG:
    """In-memory indexed knowledge base with semantic-like token matching."""

    def __init__(self, base_dir: Optional[Path] = None) -> None:
        if base_dir is None:
            # Root of project is two levels up from app/chatbot
            self.base_dir = Path(__file__).resolve().parent.parent.parent
        else:
            self.base_dir = Path(base_dir)

        self.foods: List[Dict[str, Any]] = []
        self.upper_exercises: List[Dict[str, Any]] = []
        self.lower_exercises: List[Dict[str, Any]] = []
        self.warmup_exercises: List[Dict[str, Any]] = []
        self.all_exercises: List[Dict[str, Any]] = []
        self.splits: List[Dict[str, Any]] = []
        self.home_exercises: List[Dict[str, Any]] = []
        self.home_splits: List[Dict[str, Any]] = []

        self._load_all_datasets()

    def _load_csv(self, rel_path: str) -> List[Dict[str, str]]:
        file_path = self.base_dir / rel_path
        if not file_path.is_file():
            logger.warning("Dataset file not found: %s", file_path)
            return []
        rows: List[Dict[str, str]] = []
        try:
            with open(file_path, mode="r", encoding="utf-8-sig", errors="replace") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    cleaned_row = {
                        (k.strip() if k else ""): (v.strip() if v else "")
                        for k, v in row.items()
                        if k is not None
                    }
                    rows.append(cleaned_row)
        except Exception as e:
            logger.error("Failed to load CSV %s: %s", file_path, e)
        return rows

    def _load_all_datasets(self) -> None:
        # 1. Foods
        food_rows = self._load_csv("nutration_data/food_database_100_per_serving.csv")
        for row in food_rows:
            try:
                item = {
                    "canonical_id": row.get("canonical_id", ""),
                    "name_ar": row.get("الاسم (Arabic)", ""),
                    "name_en": row.get("Food (English)", ""),
                    "category": row.get("Category", ""),
                    "category_ar": row.get("الفئة", ""),
                    "food_group": row.get("Food group", ""),
                    "serving": row.get("Serving", "100 g"),
                    "calories": float(row.get("Calories (kcal)", 0.0) or 0.0),
                    "protein": float(row.get("Protein (g)", 0.0) or 0.0),
                    "carbs": float(row.get("Carbs (g)", 0.0) or 0.0),
                    "fat": float(row.get("Total fat (g)", 0.0) or 0.0),
                    "fiber": float(row.get("Fiber (g)", 0.0) or 0.0),
                    "diet_tag": row.get("Diet tag", ""),
                    "is_egyptian": row.get("Is Egyptian Staple", "Yes"),
                }
                self.foods.append(item)
            except Exception:
                continue

        # 2. Exercises
        self.upper_exercises = self._load_csv("exercice_data/upper_body_exercises_database.csv")
        self.lower_exercises = self._load_csv("exercice_data/lower_body_exercises_database.csv")
        self.warmup_exercises = self._load_csv("exercice_data/warmup_exercises_database.csv")
        self.all_exercises = self.upper_exercises + self.lower_exercises + self.warmup_exercises

        # 3. Splits
        self.splits = self._load_csv("exercice_data/training_splits_dataset.csv")

        # 4. Isolated Home Workout Catalog & Splits
        self.home_exercises = self._load_csv("exercice_data/home_exercises_database.csv")
        self.home_splits = self._load_csv("exercice_data/home_training_splits_dataset.csv")

    def search_foods(self, query: str, limit: int = 5) -> List[Dict[str, Any]]:
        """Search foods by Arabic or English query with score ranking."""
        norm_q = normalize_arabic(query)
        # Synonym enrichment for Egyptian colloquial food names
        if "فراخ" in norm_q and "دجاج" not in norm_q:
            norm_q += " دجاج"
        if "ارز" in norm_q and "رز" not in norm_q:
            norm_q += " رز"

        raw_tokens = [t for t in norm_q.split() if len(t) > 1]
        tokens = set(raw_tokens)
        for t in raw_tokens:
            stripped = strip_arabic_prefixes(t)
            if len(stripped) > 1:
                tokens.add(stripped)

        if not tokens:
            return self.foods[:limit]

        scored: List[Tuple[float, Dict[str, Any]]] = []
        for food in self.foods:
            score = 0.0
            norm_ar = normalize_arabic(food["name_ar"])
            norm_en = food["name_en"].lower()
            norm_cat = normalize_arabic(food["category_ar"]) + " " + food["category"].lower()

            # Exact match bonus
            if norm_q in norm_ar or norm_q in norm_en:
                score += 15.0
            for t in tokens:
                if t in norm_ar:
                    score += 6.0
                if t in norm_en:
                    score += 4.0
                if t in norm_cat:
                    score += 2.0

            if score > 0:
                scored.append((score, food))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [item for _, item in scored[:limit]]

    def search_exercises(
        self,
        query: str = "",
        muscle: Optional[str] = None,
        equipment: Optional[str] = None,
        level: Optional[str] = None,
        limit: int = 5,
    ) -> List[Dict[str, Any]]:
        """Search exercises with fuzzy matching and filtering."""
        norm_q = normalize_arabic(query)
        raw_tokens = [t for t in norm_q.split() if len(t) > 1]
        tokens = set(raw_tokens)
        for t in raw_tokens:
            stripped = strip_arabic_prefixes(t)
            if len(stripped) > 1:
                tokens.add(stripped)

        scored: List[Tuple[float, Dict[str, Any]]] = []
        for ex in self.all_exercises:
            score = 0.0
            name_ar = normalize_arabic(ex.get("name_ar", ""))
            name_en = ex.get("name_en", "").lower()
            primary = (ex.get("primary_muscles", "") + " " + ex.get("category", "")).lower()
            focus = normalize_arabic(ex.get("importance_focus", ""))
            ex_eq = ex.get("equipment", "").lower()
            ex_level = ex.get("level", "").lower()

            # Filters
            if equipment and equipment.lower() not in ex_eq:
                continue
            if level and level.lower() not in ex_level:
                continue
            if muscle and (muscle.lower() not in primary and normalize_arabic(muscle) not in name_ar):
                continue

            # Query token scoring
            if norm_q:
                if norm_q in name_ar or norm_q in name_en:
                    score += 15.0
                for t in tokens:
                    if t in name_ar:
                        score += 5.0
                    if t in name_en:
                        score += 3.0
                    if t in focus:
                        score += 2.5
                    if t in primary:
                        score += 2.0
            else:
                score = 1.0

            if score > 0:
                scored.append((score, ex))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [item for _, item in scored[:limit]]

    def get_training_splits(
        self, days_per_week: Optional[int] = None, level: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Retrieve training splits by days and experience level."""
        results = []
        for s in self.splits:
            if days_per_week is not None:
                try:
                    if int(s.get("days_per_week", 0)) != days_per_week:
                        continue
                except ValueError:
                    continue
            if level is not None:
                if level.lower() not in s.get("level", "").lower():
                    continue
            results.append(s)
        return results

    def search_home_exercises(self, query: str = "", limit: int = 5) -> List[Dict[str, Any]]:
        """Search strictly inside the isolated Home exercise catalog."""
        norm_q = normalize_arabic(query)
        raw_tokens = [t for t in norm_q.split() if len(t) > 1]
        tokens = set(raw_tokens)
        for t in raw_tokens:
            stripped = strip_arabic_prefixes(t)
            if len(stripped) > 1:
                tokens.add(stripped)

        scored: List[Tuple[float, Dict[str, Any]]] = []
        for ex in self.home_exercises:
            score = 0.0
            blob = normalize_arabic(
                " ".join([
                    ex.get("name_ar", ""),
                    ex.get("name_en", ""),
                    ex.get("category", ""),
                    ex.get("muscle_ar", ""),
                    ex.get("primary_muscles", ""),
                    ex.get("importance_focus", ""),
                ])
            )
            if norm_q and norm_q in blob:
                score += 15.0
            for t in tokens:
                if t in blob:
                    score += 4.0
            if not tokens:
                score = 1.0
            if score > 0:
                scored.append((score, ex))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [item for _, item in scored[:limit]]

    def get_home_splits(self, days_per_week: Optional[int] = None) -> List[Dict[str, Any]]:
        """Retrieve Home workout schedules (2 to 6 days) strictly from home_training_splits_dataset.csv."""
        if days_per_week is None:
            return list(self.home_splits)
        return [
            s for s in self.home_splits
            if str(s.get("days_per_week", "")).strip() == str(days_per_week)
        ]

    @staticmethod
    def is_home_query(query: str) -> bool:
        """Detect whether the user is asking specifically about Home workouts."""
        norm_q = normalize_arabic(query)
        home_markers = ["بيت", "البيت", "منزل", "منزلي", "المنزل", "المنزليه", "بدون جيم", "home"]
        return any(
            re.search(rf"(?:^|[^\w\u0621-\u064A])(?:ف|ب|ل|من|في|و)?{m}", norm_q)
            for m in home_markers
        )

    def get_grounded_context_for_prompt(self, query: str, top_k: int = 10) -> str:
        """Extract most relevant food and exercise data (top_k=10), strictly separating Home vs Gym."""
        matched_foods = self.search_foods(query, limit=top_k)
        is_home = self.is_home_query(query)
        matched_exercises = (
            self.search_home_exercises(query=query, limit=top_k)
            if is_home
            else self.search_exercises(query=query, limit=top_k)
        )

        context_parts = []

        if matched_foods:
            food_lines = []
            for f in matched_foods:
                food_lines.append(
                    f"- {f['name_ar']} ({f['name_en']}): الحصة {f['serving']} | "
                    f"سعرات: {f['calories']} kcal | بروتين: {f['protein']}g | "
                    f"كارب: {f['carbs']}g | دهون: {f['fat']}g | تصنيف: {f['category_ar']}"
                )
            context_parts.append("### بيانات الأغذية المعتمدة ذات الصلة من قاعدة البيانات المصرية:\n" + "\n".join(food_lines))

        if matched_exercises:
            ex_lines = []
            label = "قاعدة بيانات تمارين المنزل (Home Only)" if is_home else "قاعدة بيانات تمارين الجيم (Gym Only)"
            for e in matched_exercises:
                ex_lines.append(
                    f"- {e.get('name_ar', '')} ({e.get('name_en', '')}): "
                    f"العضلة الأساسية: {e.get('primary_muscles', '')} | "
                    f"الأداة: {e.get('equipment', '')} | المستوى: {e.get('level', '')}\n"
                    f"  نصائح التكنيك والسلامة: {e.get('importance_focus', 'لا توجد ملاحظات')}"
                )
            context_parts.append(f"### بيانات التمارين المعتمدة ذات الصلة من {label}:\n" + "\n".join(ex_lines))

        if is_home:
            splits = self.get_home_splits()
            if splits:
                split_lines = [
                    f"- {s['days_per_week']} أيام ({s['split_type']}) - {s['day_name']}: {s['exercises']}"
                    for s in splits
                ]
                context_parts.append("### جداول التمارين المنزلية المعتمدة (2 إلى 6 أيام):\n" + "\n".join(split_lines))

        return "\n\n".join(context_parts)

    def is_in_fitness_domain(self, query: str) -> bool:
        """Strict Domain Guardrail.
        
        Verifies if query relates to fitness, bodybuilding, exercises, nutrition,
        calories, health, gym, or greetings. Rejects out-of-domain topics.
        """
        if not query or len(query.strip()) == 0:
            return True

        norm_q = normalize_arabic(query)

        # 1. Check for explicit out-of-domain non-fitness topics
        out_of_domain_blacklist = [
            "كود", "برمج", "بايثون", "جافا", "خوارزمي", "سياس", "انتخاب",
            "حرب", "رئيس", "اقتصاد", "بورصه", "فيلم", "مسلسل", "اغني",
            "عاصم", "تاريخ", "جغرافيا", "فضاء", "كواكب", "كوره", "ماتش"
        ]
        has_blacklisted = any(
            re.search(rf"(?:^|[^\w\u0621-\u064A]){bw}", norm_q)
            for bw in out_of_domain_blacklist
        )
        if has_blacklisted:
            # Only allow if explicitly combined with gym/fitness context (e.g. كود الخصم للجيم)
            gym_override = any(
                re.search(rf"(?:^|[^\w\u0621-\u064A]){kw}", norm_q)
                for kw in ["تمرين", "جيم", "دايت", "سعرات", "عضل"]
            )
            if not gym_override:
                return False

        # 2. Conversational greetings & system questions are always in domain
        friendly_keywords = [
            "سلام", "مرحبا", "اهلا", "صباح", "مساء", "شكرا", "تسلم", "الله",
            "مين انت", "من انت", "تعرف ايه", "بتعمل ايه", "وظيفتك", "مساعدتك",
            "هلا", "هاي", "ازيك", "عامل ايه", "يا كابتن", "كوتش", "help", "hello", "hi"
        ]
        for kw in friendly_keywords:
            if re.search(rf"(?:^|[^\w\u0621-\u064A]){kw}", norm_q):
                return True

        # 3. Fitness & Nutrition Domain Keywords (checked as whole words / stems)
        fitness_keywords = [
            "سعرات", "كالوري", "كالوريز", "تغذيه", "اكل", "وجبه", "وجبات", "دايت", "رجيم",
            "بروتين", "كارب", "دهون", "ماكروز", "الياف", "فيتامين", "مكمل", "مكملات",
            "بديل", "استبدال", "غذائي", "غذاء", "قيمه غذائيه", "صحي",
            "تمرين", "تمارين", "تدريب", "جيم", "عضل", "عضلات", "حديد", "فتنس", "لياقه",
            "تنشيف", "تضخيم", "تخسيس", "خساره وزن", "زياده وزن", "ثبات", "وزن", "طول",
            "صدر", "بنش", "ضهر", "ظهر", "كتف", "باي", "تراي", "ارجل", "رجل", "افخاذ",
            "بطن", "سمانه", "سواعد", "سكوات", "ديدلفت", "عقله", "متوازي", "كارديو",
            "جري", "مشي", "فول", "بيض", "فراخ", "دجاج", "لحمه", "سمك", "تونه", "جبن", "ارز", "رز",
            "شوفان", "موز", "بطاطس", "بطاطا", "مكرونه", "لبن", "زبادي", "عيش", "خبز",
            "bmr", "tdee", "bmi", "كتله الجسم", "حرق", "سعره", "ايض", "معدل الحرق",
            "نظام", "جدول", "سبليت", "split", "push", "pull", "legs", "upper", "lower",
            "full body", "اصابه", "الم", "ركبه", "قطنيه", "احماء", "اطالات",
            "بيت", "منزل", "منزلي", "home",
            "راحه", "نوم", "استشفاء", "مياه", "كرياتين", "واي بروتين", "كافيين"
        ]
        for kw in fitness_keywords:
            if re.search(rf"(?:^|[^\w\u0621-\u064A])(?:و|ف|ب|ك|ال|وال|بال|لل|ولل)?{kw}", norm_q):
                return True

        # Check against food names
        for f in self.foods:
            name_stem = strip_arabic_prefixes(normalize_arabic(f["name_ar"]))
            if len(name_stem) > 2 and re.search(rf"(?:^|[^\w\u0621-\u064A]){name_stem}", norm_q):
                return True

        # Short general prompts
        if len(norm_q.split()) <= 2 and not has_blacklisted:
            return True

        return False


# Singleton instance
knowledge_base = KnowledgeBaseRAG()
