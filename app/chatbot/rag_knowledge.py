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


def detect_language(text: str) -> str:
    """Detect primary language ('ar' or 'en') from text."""
    if not text:
        return "en"
    return "ar" if re.search(r"[\u0600-\u06FF]", text) else "en"


_STOPWORDS = {
    # English
    "what", "how", "many", "much", "give", "me", "best", "good", "for", "the",
    "and", "with", "about", "should", "can", "could", "would", "is", "are",
    "in", "of", "to", "a", "an", "my", "do", "does", "did", "have", "has",
    "after", "before", "eat", "food", "foods", "workout", "workouts",
    "exercise", "exercises", "fix", "improve", "form", "please", "tell",
    "recommend", "suggest", "need", "want", "find",
    # Arabic (already normalized: أ/إ/آ -> ا, ى/ي -> ي, ة/ه -> ه)
    "ايه", "ما", "هو", "هي", "احسن", "افضل", "عايز", "عاوز", "ممكن", "ازاي",
    "كيف", "امتي", "متي", "ليه", "كم", "كام", "في", "عن", "من", "علي",
    "لي", "ليا", "بعد", "قبل", "لو", "سمحت", "يا", "كابتن", "كوتش", "قولي",
    "اقترح", "رشحلي", "رشح", "التمرين", "تمرين", "تمارين", "اكل", "اكله",
    "وجبه", "وجبات", "صلح", "تصحيح", "اداء", "تكنيك",
}

_FOOD_SYNONYMS = {
    "بيض": "egg eggs بيض",
    "بيضه": "egg eggs بيض",
    "egg": "egg بيض",
    "eggs": "egg بيض",
    "فراخ": "chicken دجاج فراخ",
    "دجاج": "chicken دجاج",
    "صدور": "chicken breast صدر دجاج",
    "chicken": "chicken دجاج",
    "قريش": "cottage cheese جبنه قريش",
    "جبن": "cheese جبنه جبن",
    "جبنه": "cheese جبنه جبن",
    "cottage": "cottage جبنه قريش",
    "cheese": "cheese جبنه",
    "شوفان": "oats oatmeal شوفان",
    "oats": "oats شوفان",
    "oatmeal": "oats شوفان",
    "رز": "rice ارز رز",
    "ارز": "rice ارز رز",
    "rice": "rice ارز",
    "تونه": "tuna تونه",
    "tuna": "tuna تونه",
    "سمك": "fish سمك بلطي تونه سلمون",
    "fish": "fish سمك",
    "بطاطس": "potato بطاطس",
    "بطاطا": "sweet potato بطاطا",
    "potato": "potato بطاطس",
    "فول": "fava beans فول مدمس",
    "fava": "fava فول",
    "beans": "beans فول فاصوليا",
    "زبادي": "yogurt زبادي",
    "yogurt": "yogurt زبادي",
    "لحم": "beef لحم لحمه",
    "لحمه": "beef لحم",
    "beef": "beef لحم",
    "مكرونه": "pasta مكرونه",
    "pasta": "pasta مكرونه",
    "موز": "banana موز",
    "banana": "banana موز",
    "لبن": "milk حليب لبن",
    "حليب": "milk حليب",
    "milk": "milk حليب",
    "عيش": "bread خبز عيش بلدي",
    "خبز": "bread خبز",
    "bread": "bread خبز",
    "عدس": "lentils عدس",
    "lentils": "lentils عدس",
    "حمص": "chickpeas حمص",
}

_EXERCISE_SYNONYMS = {
    "صدر": "chest pectoralis بنش",
    "بنش": "chest bench press صدر",
    "chest": "chest pectoralis",
    "ضهر": "back lats row ظهر",
    "ظهر": "back lats row ظهر",
    "back": "back lats row",
    "كتف": "shoulder deltoid كتف",
    "اكتاف": "shoulder deltoid اكتاف",
    "shoulder": "shoulder deltoid",
    "shoulders": "shoulder deltoid",
    "باي": "bicep curl بايسبس",
    "بايسبس": "bicep curl بايسبس",
    "bicep": "bicep curl",
    "biceps": "bicep curl",
    "تراي": "tricep dips extension ترايسبس",
    "ترايسبس": "tricep dips extension ترايسبس",
    "tricep": "tricep dips",
    "triceps": "tricep dips",
    "رجل": "quads hamstrings glutes squat lunge ارجل",
    "ارجل": "quads hamstrings glutes squat lunge ارجل",
    "فخذ": "quads hamstrings افخاذ",
    "leg": "quads hamstrings glutes squat lunge",
    "legs": "quads hamstrings glutes squat lunge",
    "بطن": "abs core plank leg raise بطن",
    "abs": "abs core plank",
    "core": "core abs plank",
    "سكوات": "squat قرفصاء",
    "قرفصاء": "squat قرفصاء",
    "ضغط": "push up ضغط",
    "بوش": "push up ضغط",
    "بلانك": "plank بلانك",
    "لانج": "lunge طعنات",
    "متوازي": "dips غطس",
    "سوبرمان": "superman سوبرمان",
    "رفرفه": "lateral raise رفرفه",
}


def strip_arabic_prefixes(token: str) -> str:
    """Strip common Arabic prefixes (ال, وال, فال, بال, كال, لل, ولل) to match root words."""
    cleaned = re.sub(r"^(?:لل|ولل|وال|فال|بال|كال|ال|و)", "", token)
    return cleaned if len(cleaned) >= 2 else token


def _extract_search_tokens(norm_q: str, synonym_map: Dict[str, str]) -> List[str]:
    """Tokenize, remove stopwords, strip Arabic prefixes, and expand synonyms."""
    raw_tokens = [t for t in norm_q.split() if len(t) > 1]
    expanded: List[str] = []
    seen = set()

    def _add(tok: str) -> None:
        if tok and len(tok) > 1 and tok not in _STOPWORDS and tok not in seen:
            seen.add(tok)
            expanded.append(tok)

    for tok in raw_tokens:
        stripped = strip_arabic_prefixes(tok)
        if tok in _STOPWORDS or stripped in _STOPWORDS:
            continue
        _add(tok)
        _add(stripped)
        for key in (tok, stripped):
            syn = synonym_map.get(key)
            if syn:
                for s_tok in syn.split():
                    _add(s_tok)
    return expanded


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
        """Search foods by Arabic or English query with bilingual synonym & stopword handling."""
        norm_q = normalize_arabic(query)
        tokens = _extract_search_tokens(norm_q, _FOOD_SYNONYMS)

        if not tokens:
            return self.foods[:limit]

        scored: List[Tuple[float, Dict[str, Any]]] = []
        for food in self.foods:
            score = 0.0
            norm_ar = normalize_arabic(food["name_ar"])
            norm_en = food["name_en"].lower()
            norm_cat = normalize_arabic(food["category_ar"]) + " " + food["category"].lower()

            # Exact match bonus
            if norm_q and (norm_q in norm_ar or norm_q in norm_en):
                score += 15.0
            for t in tokens:
                if t in norm_ar:
                    score += 6.0
                if t in norm_en:
                    score += 4.5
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
        """Search exercises with bilingual synonym matching and filtering."""
        norm_q = normalize_arabic(query)
        tokens = _extract_search_tokens(norm_q, _EXERCISE_SYNONYMS)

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
                if tokens:
                    for t in tokens:
                        if t in name_ar:
                            score += 5.0
                        if t in name_en:
                            score += 4.0
                        if t in primary:
                            score += 3.0
                        if t in focus:
                            score += 1.5
                else:
                    score = 1.0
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
        tokens = _extract_search_tokens(norm_q, _EXERCISE_SYNONYMS)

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
        """Strict Domain Guardrail (bilingual AR/EN).

        Verifies if query relates to fitness, bodybuilding, exercises, nutrition,
        calories, health, gym, or greetings. Rejects out-of-domain topics.
        """
        if not query or len(query.strip()) == 0:
            return True

        norm_q = normalize_arabic(query)

        # 1. Check for explicit out-of-domain non-fitness topics (Arabic + English)
        out_of_domain_blacklist = [
            "كود", "برمج", "بايثون", "جافا", "خوارزمي", "سياس", "انتخاب",
            "حرب", "رئيس", "اقتصاد", "بورصه", "فيلم", "مسلسل", "اغني",
            "عاصم", "تاريخ", "جغرافيا", "فضاء", "كواكب", "كوره", "ماتش",
            "python", "javascript", "coding", "programming", "algorithm",
            "politics", "election", "president", "economy", "stock market",
            "movie", "series", "song", "capital of", "world cup",
            "history of", "geography", "weather", "football match",
        ]
        has_blacklisted = any(
            re.search(rf"(?:^|[^\w\u0621-\u064A]){re.escape(bw)}", norm_q)
            for bw in out_of_domain_blacklist
        )
        if has_blacklisted:
            # Only allow if explicitly combined with gym/fitness context
            gym_override = any(
                re.search(rf"(?:^|[^\w\u0621-\u064A]){kw}", norm_q)
                for kw in ["تمرين", "جيم", "دايت", "سعرات", "عضل", "gym", "workout", "diet", "fitness", "calorie"]
            )
            if not gym_override:
                return False

        # 2. Conversational greetings & system questions are always in domain
        friendly_keywords = [
            "سلام", "مرحبا", "اهلا", "صباح", "مساء", "شكرا", "تسلم", "الله",
            "مين انت", "من انت", "تعرف ايه", "بتعمل ايه", "وظيفتك", "مساعدتك",
            "هلا", "هاي", "ازيك", "عامل ايه", "يا كابتن", "كوتش",
            "help", "hello", "hi", "hey", "good morning", "good evening",
            "thanks", "thank you", "who are you", "what can you do",
        ]
        for kw in friendly_keywords:
            if re.search(rf"(?:^|[^\w\u0621-\u064A]){re.escape(kw)}", norm_q):
                return True

        # 3. Bilingual Fitness & Nutrition Domain Keywords (Arabic + English)
        fitness_keywords = [
            # Arabic
            "سعرات", "كالوري", "كالوريز", "تغذيه", "اكل", "وجبه", "وجبات", "دايت", "رجيم",
            "بروتين", "كارب", "دهون", "ماكروز", "الياف", "فيتامين", "مكمل", "مكملات",
            "بديل", "بدائل", "استبدال", "غذائي", "غذاء", "قيمه غذائيه", "صحي", "صحيه",
            "تمرين", "تمارين", "تدريب", "جيم", "عضل", "عضلات", "حديد", "فتنس", "لياقه",
            "تنشيف", "تضخيم", "تخسيس", "اخس", "انشف", "اضخم", "نحافه", "رشاقه", "جسم",
            "خساره وزن", "زياده وزن", "ثبات", "وزن", "طول", "حرق دهون", "بناء",
            "صدر", "بنش", "ضهر", "ظهر", "كتف", "اكتاف", "باي", "تراي", "ارجل", "رجل", "افخاذ",
            "بطن", "سمانه", "سواعد", "سكوات", "ديدلفت", "عقله", "متوازي", "كارديو",
            "ضغط", "بوش اب", "بلانك", "لانج", "سوبرمان", "رفرفه",
            "صلح", "تصحيح", "تكنيك", "اداء", "فطار", "غدا", "غداء", "عشا", "عشاء", "سناك",
            "جري", "مشي", "فول", "بيض", "فراخ", "دجاج", "لحمه", "لحم", "سمك", "تونه",
            "جبن", "قريش", "ارز", "رز", "شوفان", "موز", "بطاطس", "بطاطا", "مكرونه",
            "لبن", "حليب", "زبادي", "عيش", "خبز", "عدس", "حمص",
            "bmr", "tdee", "bmi", "كتله الجسم", "حرق", "سعره", "ايض", "معدل الحرق",
            "نظام", "جدول", "سبليت", "اصابه", "الم", "ركبه", "قطنيه", "احماء", "اطالات",
            "بيت", "منزل", "منزلي", "راحه", "نوم", "استشفاء", "مياه", "ماء", "مايه", "ميه",
            "كرياتين", "واي بروتين", "كافيين",
            # English
            "workout", "workouts", "exercise", "exercises", "gym", "fitness",
            "muscle", "muscles", "bodybuilding", "strength", "hypertrophy",
            "chest", "back", "shoulder", "shoulders", "bicep", "biceps",
            "tricep", "triceps", "leg", "legs", "quad", "quads", "hamstring",
            "glute", "glutes", "abs", "core", "calf", "calves",
            "squat", "bench", "press", "deadlift", "curl", "row", "lunge",
            "plank", "pushup", "push up", "dips", "pullup", "wall sit",
            "cardio", "run", "running", "walk", "walking", "stretch", "stretching",
            "warmup", "warm up", "form", "technique", "posture", "reps", "sets",
            "rest", "overload", "calorie", "calories", "macro", "macros",
            "protein", "carb", "carbs", "fat", "fats", "fiber", "diet",
            "nutrition", "food", "foods", "meal", "meals", "eat", "eating",
            "breakfast", "lunch", "dinner", "snack", "egg", "eggs", "chicken",
            "beef", "fish", "tuna", "oats", "oatmeal", "rice", "potato",
            "milk", "yogurt", "cheese", "cottage", "banana", "water", "hydration",
            "alternative", "alternatives", "replace", "replacement", "substitute",
            "weight", "height", "age", "lose", "loss", "gain", "bulk", "bulking",
            "cut", "cutting", "maintain", "maintenance", "lean", "fat loss",
            "supplement", "supplements", "creatine", "whey", "caffeine", "vitamin",
            "recovery", "sleep", "injury", "pain", "sore", "plan", "schedule",
            "program", "routine", "coach", "train", "training", "daily",
            "calculate", "calculator", "split", "push", "pull", "legs",
            "upper", "lower", "full body", "home",
        ]
        for kw in fitness_keywords:
            if re.search(rf"(?:^|[^\w\u0621-\u064A])(?:و|ف|ب|ك|ال|وال|بال|لل|ولل)?{re.escape(kw)}", norm_q):
                return True

        # Check against food names (Arabic stems and English words)
        for f in self.foods:
            name_stem = strip_arabic_prefixes(normalize_arabic(f["name_ar"]))
            if len(name_stem) > 2 and re.search(rf"(?:^|[^\w\u0621-\u064A]){re.escape(name_stem)}", norm_q):
                return True
            for en_word in f["name_en"].lower().split():
                if len(en_word) > 3 and re.search(rf"\b{re.escape(en_word)}\b", norm_q):
                    return True

        # Short general prompts
        if len(norm_q.split()) <= 2 and not has_blacklisted:
            return True

        return False


# Singleton instance
knowledge_base = KnowledgeBaseRAG()
