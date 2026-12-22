"""Chatbot Engine integrating LLM (Groq/Gemini), Tool Calling, and Deterministic Bilingual RAG.

Understands user natural language in Arabic & English, extracts biometrics,
queries authoritative Egyptian foods and exercise databases, pulls real CV form
coaching cues, enforces strict domain guardrails against hallucinations, and
calculates deterministic calories/macros.
"""

from __future__ import annotations

import logging
import os
import re
import time
from typing import Any, Dict, List, Optional, Tuple
import uuid

from dotenv import load_dotenv

from app.chatbot.bot_tools import (
    calculate_biometrics_and_calories,
    find_food_alternatives,
)
from app.chatbot.rag_knowledge import detect_language, knowledge_base, normalize_arabic

load_dotenv()

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """أنت المساعد الذكي المعتمد لتطبيق Smart Adaptive Gym، وخبير متخصص في التغذية الرياضية وبرامج التدريب المبنية على أسس علمية (NASM / ACE / ACSM / USDA / FAO).

### 1. قواعد الالتزام بالبيانات ومنع الهلوسة (Strict RAG Grounding):
- المصدر الوحيد: اعتمد حصرياً في إجاباتك على السياق المرفق (Retrieved Context) فقط. يُمنع منعاً باتاً إضافة أي تمارين، أطعمة، سعرات، أو نصائح تدريبية غير موجودة صراحةً في السياق.
- منع الهلوسة التبريرية (No Rationalization): إذا لم تجد تمريناً أو طعاماً معيناً في السياق المرفق، اذكر ذلك بوضوح واختصار.
- الالتزام بالتخصص الرياضي: إذا خرج السؤال عن نطاق اللياقة البدنية والتمارين والتغذية، ارفض الإجابة بلباقة فوراً والتزم بحدود المنصة.
- اللغة: أجب دائماً بنفس لغة سؤال المستخدم (العربية للسؤال العربي، والإنجليزية للسؤال الإنجليزي).

### 2. قواعد الفلترة والتعامل مع التمارين (Exercise Matching Rules):
- التطابق الدقيق مع معايير المستخدم: المستوى التدريبي، الأداة المتاحة (Dumbbell / Machine / Home Bodyweight)، والعضلة المستهدفة.

### 3. قواعد الحسابات الغذائية (Nutrition & Macros Precision):
- جميع القيم الغذائية في السياق محسوبة لكل 100 جرام.
- عند طلب حساب وجبة بأوزان مختلفة: القيمة = (القيمة لكل 100 جم × الوزن بالجرام) / 100.

### 4. أسلوب الإجابة والتنسيق (Formatting & Token Control):
- ادخل في صلب الإجابة من السطر الأول واستخدم القوائم النقطية والخط العريض (**Bold**) في حدود 250–350 كلمة.
"""

OUT_OF_DOMAIN_RESPONSE = (
    "عذراً يا بطل! 🏋️‍♂️ أنا المساعد الذكي المتخصص فقط في **اللياقة البدنية، كمال الأجسام، التغذية الرياضية، وحساب السعرات** لمنصة Smart Adaptive Gym.\n\n"
    "لا يمكنني الإجابة عن مواضيع خارج هذا التخصص الرياضي والغذائي.\n"
    "يسعدني جداً مساعدتك في تمرينك، حساب سعراتك بدقة، أو ترشيح أكلات مصرية مناسبة لدايتك اليوم! كيف أقدر أساعدك؟ 💪"
)

OUT_OF_DOMAIN_RESPONSE_EN = (
    "Sorry, champ! 🏋️‍♂️ I'm your **Smart Adaptive Gym** AI Coach, specialized strictly in **fitness, strength training, sports nutrition, and calorie/macro planning**.\n\n"
    "I can't answer questions outside that domain, but I'd love to help with your workouts, exercise form, Egyptian food swaps, or daily calorie targets!"
)


# ---------------------------------------------------------------------------
# Form Coaching Catalog (linked to live CV COACH_TIPS_I18N)
# ---------------------------------------------------------------------------

_FORM_EXERCISE_MAP: List[Tuple[List[str], str, str, str, List[str]]] = [
    (
        ["squat", "سكوات", "قرفصاء"],
        "Squat",
        "السكوات (القرفصاء)",
        "side",
        ["depth", "chest_up", "knee_travel", "stand_full"],
    ),
    (
        ["push up", "pushup", "push-up", "ضغط", "بوش اب"],
        "Push Up",
        "تمرين الضغط",
        "side",
        ["pushup_depth", "hip_sag", "hip_pike", "pushup_lockout"],
    ),
    (
        ["bicep curl", "bicep", "بايسبس", "باي"],
        "Bicep Curl",
        "بايسبس كيرل",
        "side",
        ["curl_higher", "extend", "elbow_pin", "lean"],
    ),
    (
        ["hammer curl", "hammer", "هامر"],
        "Hammer Curl",
        "هامر كيرل",
        "side",
        ["neutral_grip", "hammer_higher", "extend", "hammer_momentum"],
    ),
    (
        ["plank", "بلانك"],
        "Plank",
        "تمرين البلانك",
        "side",
        ["hip_sag", "hip_pike", "hip_arch", "knee_bend"],
    ),
    (
        ["lunge", "lunges", "لانج", "طعنات"],
        "Lunge",
        "تمرين الطعنات (اللانج)",
        "side",
        ["knee_forward", "lunge_depth", "lunge_torso"],
    ),
    (
        ["wall sit", "وول سيت", "حائط"],
        "Wall Sit",
        "ثبات الحائط (Wall Sit)",
        "side",
        ["wall_sit_depth", "wall_sit_back", "wall_sit_knees", "wall_sit_hands"],
    ),
    (
        ["glute bridge", "bridge", "جلوت بريدج", "رفع الحوض"],
        "Glute Bridge",
        "رفع الحوض (Glute Bridge)",
        "side",
        ["bridge_height", "glute_squeeze", "bridge_overarch", "bridge_feet"],
    ),
    (
        ["chest fly", "fly", "فراشه", "تفتيح"],
        "Chest Fly",
        "تفتيح الصدر (Chest Fly)",
        "front",
        ["fly_squeeze", "fly_stretch", "fly_elbow_bend", "fly_overstretch"],
    ),
    (
        ["superman", "سوبرمان"],
        "Superman",
        "تمرين سوبرمان",
        "side",
        ["superman_lift", "superman_neck", "superman_knees"],
    ),
    (
        ["bent over row", "bent-over row", "row", "سحب منحني", "بنت اوفر"],
        "Bent-Over Row",
        "سحب منحني للظهر (Bent-Over Row)",
        "side",
        ["row_torso_angle", "row_pull", "row_back_straight", "row_momentum"],
    ),
    (
        ["shoulder press", "overhead press", "دفع الكتف", "كتف علوي"],
        "Shoulder Press",
        "دفع الكتف العلوي (Shoulder Press)",
        "front",
        ["shoulder_press_elbow", "shoulder_press_up", "shoulder_press_sym", "press_back_arch"],
    ),
    (
        ["lateral raise", "رفرفه", "رفرفة"],
        "Lateral Raise",
        "رفرفة جانبية للأكتاف (Lateral Raise)",
        "front",
        ["lateral_height", "lateral_wrists_high", "lateral_shrug", "lateral_momentum"],
    ),
    (
        ["dips", "ديبس", "متوازي", "غطس"],
        "Dips",
        "غطس المقعد / المتوازي (Dips)",
        "side",
        ["dips_depth", "bench_dist", "dips_overstretch", "dips_lockout"],
    ),
    (
        ["overhead tricep", "tricep", "ترايسبس", "تراي"],
        "Overhead Tricep",
        "ترايسبس علوي خلف الرأس",
        "side",
        ["tricep_arm_vertical", "tricep_elbow_flare", "tricep_depth", "tricep_lockout"],
    ),
    (
        ["leg raise", "رفع الساقين", "ليج ريز"],
        "Leg Raise",
        "رفع الساقين للبطن (Leg Raise)",
        "side",
        ["leg_raise_up", "leg_raise_down", "leg_raise_back_arch", "leg_raise_knees"],
    ),
]


def _get_coach_tips_i18n() -> Dict[str, Dict[str, str]]:
    try:
        from app.services.cv_engine import COACH_TIPS_I18N
        return COACH_TIPS_I18N
    except Exception:
        return {}


def _clean_text(value: str) -> str:
    return value.strip()


def _has_exercise_keywords(norm_q: str) -> bool:
    return any(
        kw in norm_q
        for kw in [
            "تمرين", "تمارين", "عضلة", "عضلات", "صدر", "ظهر", "ضهر", "كتف", "باي", "تراي",
            "ارجل", "رجل", "سكوات", "بنش", "عقله", "ديدلفت", "بطن", "جدول", "سبليت", "ppl",
            "workout", "exercise", "chest", "back", "shoulder", "bicep", "tricep", "squat",
            "bench", "deadlift", "plank", "lunge", "push up", "split",
        ]
    )


class ChatSession:
    """Stores conversation turns and extracted biometric state for a user session."""

    def __init__(self, session_id: str) -> None:
        self.session_id = session_id
        self.messages: List[Dict[str, str]] = []
        self.state: Dict[str, Any] = {
            "weight_kg": None,
            "height_cm": None,
            "age": None,
            "sex": None,
            "goal": None,
            "training_days": None,
            "fitness_level": "intermediate",
            "meal_frequency": 4,
        }
        self.last_active = time.time()

    def add_message(self, role: str, content: str) -> None:
        self.messages.append({"role": role, "content": content})
        self.last_active = time.time()
        if len(self.messages) > 20:
            self.messages = self.messages[-20:]

    def apply_user_profile(self, user_profile: Optional[Dict[str, Any]]) -> None:
        """Seed missing biometric fields from the authenticated/cached mobile profile."""
        if not isinstance(user_profile, dict) or not user_profile:
            return

        if not self.state["weight_kg"]:
            w = user_profile.get("weight_kg") or user_profile.get("weight")
            if isinstance(w, (int, float)) and 30 <= float(w) <= 250:
                self.state["weight_kg"] = float(w)

        if not self.state["height_cm"]:
            h = user_profile.get("height_cm") or user_profile.get("height")
            if isinstance(h, (int, float)) and 100 <= float(h) <= 240:
                self.state["height_cm"] = float(h)

        if not self.state["age"]:
            a = user_profile.get("age")
            if isinstance(a, (int, float)) and 10 <= int(a) <= 90:
                self.state["age"] = int(a)

        if not self.state["sex"]:
            g = str(user_profile.get("gender") or user_profile.get("sex") or "").strip().lower()
            if g in ("male", "m", "ذكر"):
                self.state["sex"] = "male"
            elif g in ("female", "f", "انثى", "أنثى"):
                self.state["sex"] = "female"

        if not self.state["goal"]:
            raw_goal = str(user_profile.get("goal") or "").strip().lower()
            if any(k in raw_goal for k in ("lose", "cut", "تنشيف", "تخسيس")):
                self.state["goal"] = "cutting"
            elif any(k in raw_goal for k in ("build", "muscle", "bulk", "تضخيم")):
                self.state["goal"] = "bulking"
            elif any(k in raw_goal for k in ("maintain", "endurance", "flex", "ثبات")):
                self.state["goal"] = "maintenance"

        if not self.state["training_days"]:
            td = user_profile.get("training_days")
            if isinstance(td, (int, float)) and 2 <= int(td) <= 6:
                self.state["training_days"] = min(5, max(2, int(td)))

        lvl = str(user_profile.get("fitness_level") or "").strip().lower()
        if lvl in ("beginner", "intermediate", "advanced"):
            self.state["fitness_level"] = lvl

        meals = user_profile.get("meals_per_day") or user_profile.get("meal_frequency")
        if isinstance(meals, (int, float)) and 3 <= int(meals) <= 6:
            self.state["meal_frequency"] = int(meals)

    def update_state_from_text(self, text: str) -> Dict[str, Any]:
        """Extract biometrics and goals from natural Arabic or English text."""
        norm = normalize_arabic(text)

        # 1. Sex
        male_pattern = r"(?:^|[^\w\u0621-\u064A])(?:و)?(ذكر|ولد|شاب|رجل|راجل|male|man|boy)(?:$|[^\w\u0621-\u064A])"
        female_pattern = r"(?:^|[^\w\u0621-\u064A])(?:و)?(انثي|انثى|بنت|فتاه|فتاة|سيده|سيدة|ست|female|woman|girl)(?:$|[^\w\u0621-\u064A])"
        if re.search(male_pattern, norm):
            self.state["sex"] = "male"
        elif re.search(female_pattern, norm):
            self.state["sex"] = "female"

        # 2. Weight
        for m in re.finditer(r"(?:وزني|الوزن|وزن|weight)\s*[:=]?\s*(\d{2,3}(?:\.\d+)?)", norm):
            val = float(m.group(1))
            if 30 <= val <= 250:
                self.state["weight_kg"] = val
        m_w_unit = re.search(r"(\d{2,3}(?:\.\d+)?)\s*(?:كجم|كيلو|كغ|kg|kgs)", norm)
        if m_w_unit:
            val = float(m_w_unit.group(1))
            if 30 <= val <= 250:
                self.state["weight_kg"] = val

        # 3. Height
        for m in re.finditer(r"(?:طولي|الطول|طول|height)\s*[:=]?\s*(\d{2,3}(?:\.\d+)?)", norm):
            val = float(m.group(1))
            if 100 <= val <= 240:
                self.state["height_cm"] = val
            elif 1.2 <= val <= 2.4:
                self.state["height_cm"] = round(val * 100, 1)

        m_h_unit = re.search(r"(\d{2,3}(?:\.\d+)?)\s*(?:سم|سنتيمتر|cm)", norm)
        if m_h_unit:
            val = float(m_h_unit.group(1))
            if 100 <= val <= 240:
                self.state["height_cm"] = val

        # 4. Age
        for m in re.finditer(r"(?:عمري|سني|السن|العمر|age)\s*[:=]?\s*(\d{1,2})", norm):
            val = int(m.group(1))
            if 10 <= val <= 90:
                self.state["age"] = val

        m_a_unit = re.search(r"(\d{1,2})\s*(?:سنه|سنة|عام|years\s*old|years|yrs|yo)", norm)
        if m_a_unit:
            val = int(m_a_unit.group(1))
            if 10 <= val <= 90:
                self.state["age"] = val

        # 5. Goal
        cutting_pattern = r"(?:^|[^\w\u0621-\u064A])(?:و)?(تنشيف|انشف|تخسيس|اخس|خساره|انزل|انحف|cutting|cut|lose weight|fat loss)(?:$|[^\w\u0621-\u064A])"
        bulking_pattern = r"(?:^|[^\w\u0621-\u064A])(?:و)?(تضخيم|اضخم|زياده|ازيد|عضل|بناء عضل|bulking|bulk|build muscle|gain weight)(?:$|[^\w\u0621-\u064A])"
        maintenance_pattern = r"(?:^|[^\w\u0621-\u064A])(?:و)?(ثبات|اثبت|يثبت|تثبيت|محافظه|حفاظ|maintenance|maintain)(?:$|[^\w\u0621-\u064A])"

        if re.search(cutting_pattern, norm):
            self.state["goal"] = "cutting"
        elif re.search(bulking_pattern, norm):
            self.state["goal"] = "bulking"
        elif re.search(maintenance_pattern, norm):
            self.state["goal"] = "maintenance"

        # 6. Training days
        if "يومين" in norm:
            self.state["training_days"] = 2
        else:
            days_match = re.search(r"(\d)\s*(?:ايام|أيام|يوم|مرات|sessions|days)", norm)
            if days_match:
                val = int(days_match.group(1))
                if 2 <= val <= 7:
                    self.state["training_days"] = min(5, max(2, val))
            elif re.search(r"بتمرن\s*(\d)", norm):
                val = int(re.search(r"بتمرن\s*(\d)", norm).group(1))
                if 2 <= val <= 7:
                    self.state["training_days"] = min(5, max(2, val))

        # Heuristic for multiple numbers if labels weren't used
        raw_nums = re.findall(r"\b\d{2,3}\b", norm)
        if len(raw_nums) >= 3 and not (self.state["weight_kg"] and self.state["height_cm"] and self.state["age"]):
            for num_str in raw_nums:
                num = float(num_str)
                if 140 <= num <= 215 and not self.state["height_cm"]:
                    self.state["height_cm"] = num
                elif 40 <= num <= 135 and not self.state["weight_kg"]:
                    self.state["weight_kg"] = num
                elif 14 <= num <= 70 and not self.state["age"]:
                    self.state["age"] = int(num)

        return self.state


class ChatbotEngine:
    """Orchestrates conversations using Groq/Gemini with RAG grounding or bilingual deterministic RAG."""

    def __init__(self) -> None:
        self.sessions: Dict[str, ChatSession] = {}
        self.groq_client: Optional[Any] = None
        self.gemini_client: Optional[Any] = None
        self._init_groq_client()
        self._init_gemini_client()

    def _init_groq_client(self) -> None:
        api_key = os.getenv("GROQ_API_KEY")
        if not api_key:
            logger.info("GROQ_API_KEY not set.")
            self.groq_client = None
            return

        try:
            from groq import Groq
            self.groq_client = Groq(api_key=api_key, max_retries=1, timeout=6.0)
            logger.info("Groq Client initialized successfully.")
        except Exception as e:
            logger.warning("Could not initialize Groq Client: %s", e)
            self.groq_client = None

    def _init_gemini_client(self) -> None:
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            logger.info("GEMINI_API_KEY not set. Using Deterministic RAG & Knowledge Agent.")
            self.gemini_client = None
            return

        try:
            from google import genai
            self.gemini_client = genai.Client(api_key=api_key)
            logger.info("Gemini Client initialized successfully.")
        except Exception as e:
            logger.warning("Could not initialize Gemini Client: %s. Falling back to local agent.", e)
            self.gemini_client = None

    def get_or_create_session(self, session_id: Optional[str]) -> ChatSession:
        if not session_id:
            session_id = str(uuid.uuid4())
        if session_id not in self.sessions:
            # Bound memory on small free-tier instances: evict oldest sessions.
            while len(self.sessions) >= 200:
                self.sessions.pop(next(iter(self.sessions)))
            self.sessions[session_id] = ChatSession(session_id)
        return self.sessions[session_id]

    def clear_session(self, session_id: str) -> bool:
        if session_id in self.sessions:
            del self.sessions[session_id]
            return True
        return False

    def process_message(
        self,
        message: str,
        session_id: Optional[str] = None,
        user_profile: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Main entry point to process a user's chat message."""
        session = self.get_or_create_session(session_id)
        user_text = _clean_text(message)
        lang = detect_language(user_text)
        session.add_message("user", user_text)

        # 1. Guardrail Check: Strictly Out-of-Domain Detection
        if not knowledge_base.is_in_fitness_domain(user_text):
            response_text = OUT_OF_DOMAIN_RESPONSE if lang == "ar" else OUT_OF_DOMAIN_RESPONSE_EN
            session.add_message("assistant", response_text)
            return {
                "session_id": session.session_id,
                "response": response_text,
                "engine_used": "guardrail_safety",
                "extracted_state": session.state,
                "data": None,
            }

        # 2. Seed session state from profile (if any) then extract biometrics from text
        session.apply_user_profile(user_profile)
        updated_state = session.update_state_from_text(user_text)

        # 3. Check if user intends to calculate PERSONAL calories / biometric assessment
        norm_q = normalize_arabic(user_text)

        has_food_keywords = any(
            re.search(rf"(?:^|[^\w\u0621-\u064A]){re.escape(food_term)}", norm_q)
            for food_term in [
                "جبن", "قريش", "شوفان", "بيض", "فول", "تون", "بطاطس", "رز", "ارز",
                "مكرون", "دجاج", "فراخ", "لحم", "زبادي", "سمك", "موز", "لبن",
                "egg", "eggs", "chicken", "oats", "rice", "tuna", "potato", "yogurt",
                "cottage", "beef", "fish", "banana", "milk", "bread",
            ]
        )

        has_exercise_keywords = _has_exercise_keywords(norm_q)

        has_just_provided_biometrics = bool(
            re.search(
                r"(?:وزني|طولي|عمري|سني|weight|height|age|\d{2,3}\s*(?:كجم|كيلو|سم|سنه|سنة|kg|cm))",
                norm_q,
            )
        )

        is_explicit_personal_calc = any(
            kw in norm_q
            for kw in [
                "احسب", "احسبلي", "سعراتي", "احتياجي", "ماكروزي",
                "دايت يخسس", "يخسسني", "نظام دايت", "انزل وزني",
                "عايز انشف", "عايز اضخم", "عايز اخس", "تخسيس وزني",
                "daily calories", "my calories", "calculate calories",
                "my macros", "calorie target", "how many calories",
                "bmr", "tdee", "daily calorie",
            ]
        )

        is_calorie_calc_intent = (
            (is_explicit_personal_calc or has_just_provided_biometrics)
            and not has_exercise_keywords
            and not (has_food_keywords and not has_just_provided_biometrics)
        )

        if is_calorie_calc_intent:
            missing_fields = []
            if not updated_state["weight_kg"]:
                missing_fields.append("الوزن (بالكيلوجرام)" if lang == "ar" else "Weight (kg)")
            if not updated_state["height_cm"]:
                missing_fields.append("الطول (بالسنتيمتر)" if lang == "ar" else "Height (cm)")
            if not updated_state["age"]:
                missing_fields.append("العمر (بالسنوات)" if lang == "ar" else "Age (years)")
            if not updated_state["sex"]:
                missing_fields.append("النوع (ذكر أو أنثى)" if lang == "ar" else "Sex (male or female)")

            if not missing_fields:
                calc_result = calculate_biometrics_and_calories(
                    weight_kg=updated_state["weight_kg"],
                    height_cm=updated_state["height_cm"],
                    age=updated_state["age"],
                    sex=updated_state["sex"],
                    goal=updated_state.get("goal") or "cutting",
                    training_days=updated_state.get("training_days") or 4,
                    fitness_level=updated_state.get("fitness_level") or "intermediate",
                    meal_frequency=updated_state.get("meal_frequency") or 4,
                )

                if calc_result["success"]:
                    if lang == "ar":
                        summary = calc_result["summary_text_ar"]
                        extra_tip = (
                            "\n\n💡 **نصيحة الكابتن:** تقدر تطلب مني الآن ترشيح وجبات مصرية تغطي الماكروز دي "
                            "أو تسألني عن بدائل الأطعمة وتمارين هدفك! 🎯"
                        )
                    else:
                        bio = calc_result["biometrics"]
                        macros = calc_result["macros"]
                        inp = calc_result["inputs"]
                        goal_key = updated_state.get("goal") or "cutting"
                        goal_en_map = {
                            "bulking": "Bulking (+12% surplus)",
                            "cutting": "Cutting (-20% deficit)",
                            "maintenance": "Maintenance (0%)",
                        }
                        summary = (
                            f"✅ **Scientific Biometric Assessment (Mifflin-St Jeor):**\n"
                            f"- **Profile:** {updated_state['weight_kg']} kg, {updated_state['height_cm']} cm, "
                            f"{updated_state['age']} yrs ({inp['training_days'].replace('أيام أسبوعياً', 'days/week')})\n"
                            f"- **BMI:** {bio['bmi']}\n"
                            f"- **BMR:** {bio['bmr_kcal']:,.0f} kcal/day\n"
                            f"- **TDEE:** {bio['tdee_kcal']:,.0f} kcal/day\n"
                            f"- **Daily Target ({goal_en_map.get(goal_key, goal_key)}):** **{bio['target_calories']:,.0f} kcal/day**\n\n"
                            f"📊 **Recommended Daily Macros:**\n"
                            f"- 🥩 **Protein:** {macros['protein_g']:.1f} g ({macros['protein_calories']:,.0f} kcal)\n"
                            f"- 🥑 **Healthy Fats:** {macros['fat_g']:.1f} g ({macros['fat_calories']:,.0f} kcal)\n"
                            f"- 🍚 **Carbs:** {macros['carbs_g']:.1f} g ({macros['carbs_calories']:,.0f} kcal)"
                        )
                        extra_tip = (
                            "\n\n💡 **Coach Tip:** Ask me for Egyptian high-protein meal ideas or food swaps that fit these macros!"
                        )
                    full_response = summary + extra_tip
                    session.add_message("assistant", full_response)
                    return {
                        "session_id": session.session_id,
                        "response": full_response,
                        "engine_used": "deterministic_scientific_calculator",
                        "extracted_state": session.state,
                        "data": calc_result,
                    }
            else:
                if lang == "ar":
                    reply = (
                        "من عيوني يا بطل! 🎯 عشان أحسبلك سعراتك والماكروز بدقة علمية وفق معادلة Mifflin-St Jeor، "
                        "محتاج منك تكملي البيانات التالية:\n\n"
                        + "\n".join([f"- **{field}**" for field in missing_fields])
                        + "\n\nاكتبهملي في رسالة واحدة (مثلاً: وزني 80 طولي 178 عمري 24 ذكر هدفي تنشيف) وهحسبلك الاحتياج فوراً! 💪"
                    )
                else:
                    reply = (
                        "I'd love to calculate your exact calories & macros using Mifflin-St Jeor! 🎯\n"
                        "Please share the missing details:\n\n"
                        + "\n".join([f"- **{field}**" for field in missing_fields])
                        + "\n\nExample: *weight 80 kg, height 178 cm, age 24, male, goal cutting*."
                    )
                session.add_message("assistant", reply)
                return {
                    "session_id": session.session_id,
                    "response": reply,
                    "engine_used": "slot_filling_inquiry",
                    "extracted_state": session.state,
                    "data": {"missing_fields": missing_fields},
                }

        # 4. If Groq API is available, generate ultra-fast response with RAG grounding
        if self.groq_client is not None:
            try:
                groq_response = self._call_groq_with_rag(user_text, session, lang)
                if groq_response:
                    session.add_message("assistant", groq_response)
                    return {
                        "session_id": session.session_id,
                        "response": groq_response,
                        "engine_used": "groq_llm_rag",
                        "extracted_state": session.state,
                        "data": None,
                    }
            except Exception as e:
                logger.error("Groq invocation failed: %s. Trying next provider.", e)

        # 5. If Gemini API is available, try generative response with RAG grounding
        if self.gemini_client is not None:
            try:
                gen_response = self._call_gemini_with_rag(user_text, session, lang)
                if gen_response:
                    session.add_message("assistant", gen_response)
                    return {
                        "session_id": session.session_id,
                        "response": gen_response,
                        "engine_used": "gemini_llm_rag",
                        "extracted_state": session.state,
                        "data": None,
                    }
            except Exception as e:
                logger.error("Gemini invocation failed: %s. Using deterministic fallback.", e)

        # 6. Fallback: Intelligent Bilingual Deterministic RAG + Sports Science Coach
        fallback_resp, attached_data = self._generate_deterministic_rag_response(user_text, session, lang)
        session.add_message("assistant", fallback_resp)
        return {
            "session_id": session.session_id,
            "response": fallback_resp,
            "engine_used": "deterministic_rag_agent",
            "extracted_state": session.state,
            "data": attached_data,
        }

    def _call_groq_with_rag(self, user_text: str, session: ChatSession, lang: str) -> Optional[str]:
        """Call Groq API with grounded RAG context from verified datasets (top_k=10)."""
        grounded_context = knowledge_base.get_grounded_context_for_prompt(user_text, top_k=10)

        messages = [{"role": "system", "content": SYSTEM_PROMPT}]
        for msg in session.messages[-6:]:
            role = "user" if msg["role"] == "user" else "assistant"
            messages.append({"role": role, "content": msg["content"]})

        lang_instruction = (
            "أجب باللغة العربية بأسلوب مشجع ومباشر دون اختراع أرقام."
            if lang == "ar"
            else "Reply in clear, motivating English grounded strictly in the retrieved context without inventing numbers."
        )
        user_prompt_with_rag = (
            f"Retrieved Context from Smart Adaptive Gym database:\n"
            f"{grounded_context}\n\n"
            f"User Question: {user_text}\n\n"
            f"{lang_instruction}"
        )
        messages.append({"role": "user", "content": user_prompt_with_rag})

        models_to_try = ["llama-3.3-70b-versatile", "llama-3.1-8b-instant", "qwen/qwen3-32b", "allam-2-7b"]
        for m in models_to_try:
            try:
                completion = self.groq_client.chat.completions.create(
                    model=m,
                    messages=messages,
                    temperature=0.3,
                    max_tokens=2048,
                )
                content = (
                    (completion.choices[0].message.content or "").strip()
                    if completion.choices
                    else ""
                )
                if content:
                    return content
            except Exception as err:
                logger.warning("Groq model %s failed: %s", m, err)
                continue
        return None

    def _call_gemini_with_rag(self, user_text: str, session: ChatSession, lang: str) -> Optional[str]:
        """Call Gemini LLM with grounded RAG context from the project datasets."""
        from google.genai import types

        grounded_context = knowledge_base.get_grounded_context_for_prompt(user_text, top_k=10)

        recent_history = []
        for msg in session.messages[-6:]:
            role = "user" if msg["role"] == "user" else "model"
            recent_history.append(f"{role.upper()}: {msg['content']}")

        lang_instruction = (
            "أجب باللغة العربية بأسلوب مشجع ومباشر مع الالتزام بالحقائق."
            if lang == "ar"
            else "Reply in clear, motivating English grounded strictly in the retrieved facts."
        )
        full_prompt = (
            f"Conversation history:\n{chr(10).join(recent_history)}\n\n"
            f"Retrieved Context:\n{grounded_context}\n\n"
            f"Current Question: {user_text}\n\n"
            f"{lang_instruction}"
        )

        config = types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            temperature=0.3,
            max_output_tokens=2048,
        )

        response = self.gemini_client.models.generate_content(
            model="gemini-2.5-flash",
            contents=full_prompt,
            config=config,
        )
        return response.text

    def _format_foods_response(
        self, foods: List[Dict[str, Any]], lang: str, header_ar: str, header_en: str, grams_override: Optional[float] = None
    ) -> str:
        lines = [header_ar if lang == "ar" else header_en, ""]
        scale = (grams_override / 100.0) if grams_override and grams_override > 0 else 1.0
        for f in foods:
            cals = round(f["calories"] * scale, 1)
            prot = round(f["protein"] * scale, 1)
            carbs = round(f["carbs"] * scale, 1)
            fat = round(f["fat"] * scale, 1)
            fiber = round(f["fiber"] * scale, 1)
            portion = f"{int(grams_override)} g" if grams_override else f["serving"]
            if lang == "ar":
                lines.append(
                    f"🍽️ **{f['name_ar']}** ({f['name_en']}) — {portion}:\n"
                    f"- **السعرات:** {cals} kcal | **البروتين:** {prot}g | **الكارب:** {carbs}g | **الدهون:** {fat}g | **الألياف:** {fiber}g\n"
                    f"- **التصنيف:** {f['category_ar']} ({f['diet_tag']})\n"
                )
            else:
                lines.append(
                    f"🍽️ **{f['name_en']}** ({f['name_ar']}) — {portion}:\n"
                    f"- **Calories:** {cals} kcal | **Protein:** {prot}g | **Carbs:** {carbs}g | **Fat:** {fat}g | **Fiber:** {fiber}g\n"
                    f"- **Category:** {f['category']} ({f['diet_tag']})\n"
                )
        return "\n".join(lines)

    def _build_form_coaching_reply(self, user_text: str, norm_q: str, lang: str) -> Optional[Tuple[str, Any]]:
        """Answer form/technique questions using real CV coaching cues + exercise dataset."""
        is_form_query = any(
            kw in norm_q
            for kw in [
                "اصلح", "تصحيح", "تكنيك", "اداء", "اخلي بالي", "اخطاء", "غلط", "صح",
                "fix", "form", "technique", "posture", "mistake", "mistakes", "how to do", "proper",
            ]
        )
        if not is_form_query:
            return None

        tips_i18n = _get_coach_tips_i18n()

        for keywords, name_en, name_ar, view, tip_keys in _FORM_EXERCISE_MAP:
            if any(k in norm_q for k in keywords):
                cues = []
                for key in tip_keys:
                    entry = tips_i18n.get(key)
                    if entry:
                        text = entry.get(lang) or entry.get("en") or ""
                        if text and text not in cues:
                            cues.append(text)
                if lang == "ar":
                    view_label = "أمام الكاميرا (Front View)" if view == "front" else "بالجنب للكاميرا (Side View)"
                    lines = [f"🎯 **دليل تصحيح تكنيك {name_ar} ({name_en}):**\n"]
                    for cue in cues:
                        lines.append(f"✅ {cue}")
                    lines.append(
                        f"\n📷 **نصيحة AI Camera:** تقدر تفتح التمرين ده في الكاميرا الذكية ({view_label}) وهنصححلك الزوايا لحظياً بالصوت!"
                    )
                else:
                    view_label = "Front View" if view == "front" else "Side View"
                    lines = [f"🎯 **Proper Form Guide for {name_en}:**\n"]
                    for cue in cues:
                        lines.append(f"✅ {cue}")
                    lines.append(
                        f"\n📷 **AI Camera Tip:** Open **{name_en}** in Live Workout Tracking ({view_label}) for real-time joint & voice coaching!"
                    )
                return "\n".join(lines), {"exercise": name_en, "cues": cues, "camera_view": view}

        # Try matching an exercise from the CSV dataset for technique notes
        ex_matches = knowledge_base.search_exercises(query=user_text, limit=3)
        if ex_matches:
            if lang == "ar":
                lines = ["🎯 **إرشادات الأداء السليم من قاعدة بيانات التمارين:**\n"]
                for ex in ex_matches:
                    lines.append(f"🏋️ **{ex.get('name_ar', '')}** ({ex.get('name_en', '')}):\n- {ex.get('importance_focus', '')}\n")
            else:
                lines = ["🎯 **Technique & Safety Guidelines:**\n"]
                for ex in ex_matches:
                    lines.append(
                        f"🏋️ **{ex.get('name_en', '')}** ({ex.get('primary_muscles', '')}, {ex.get('equipment', '')}):\n"
                        f"- Control the eccentric (lowering) phase, keep your core braced, and use full range of motion.\n"
                    )
            return "\n".join(lines), ex_matches

        return None

    def _generate_deterministic_rag_response(
        self, user_text: str, session: ChatSession, lang: str = "ar"
    ) -> Tuple[str, Any]:
        """Bilingual high-precision deterministic RAG + Sports Science Coach."""
        norm_q = normalize_arabic(user_text)

        # 0. Greeting check (pure greeting without specific question)
        greeting_words = ["سلام", "مرحبا", "اهلا", "صباح", "مساء", "ازيك", "عامل ايه", "هلا", "هاي", "hello", "hi", "hey"]
        if any(re.search(rf"(?:^|[^\w\u0621-\u064A]){re.escape(w)}(?:$|[^\w\u0621-\u064A])", norm_q) for w in greeting_words) and len(norm_q.split()) <= 5:
            if lang == "ar":
                return (
                    "أهلاً بك يا بطل! 👋 أنا مساعدك الذكي في منصة **Smart Adaptive Gym**.\n\n"
                    "أقدر أساعدك فوراً في:\n"
                    "1. 🎯 **حساب سعراتك والماكروز بدقة** (مثال: *احسب سعراتي وزني 80 طولي 180 عمري 24 ذكر هدف تنشيف*).\n"
                    "2. 🥗 **سعرات وبدائل الأكلات المصرية** (مثل: *بديل الفراخ* أو *اكل بعد التمرين* أو *سعرات البيض*).\n"
                    "3. 💪 **تمارين الجيم والمنزل وتصحيح التكنيك** (مثل: *اقترح تمرين صدر* أو *كيف أصلح السكوات؟*).\n\n"
                    "تحب نبدأ بإيه اليوم؟",
                    None,
                )
            return (
                "Hey champ! 👋 I'm your **Smart Adaptive Gym** AI Coach.\n\n"
                "Here is what I can help you with right now:\n"
                "1. 🎯 **Calorie & Macro Calculator** (e.g., *Daily calories: 80 kg, 180 cm, 24 yo, male, cutting*).\n"
                "2. 🥗 **Egyptian Food Nutrition & Smart Swaps** (e.g., *How many calories in eggs?* or *Food alternatives*).\n"
                "3. 💪 **Gym & Home Workouts + Form Fixes** (e.g., *Chest workout* or *Fix squat form*).\n\n"
                "What are we focusing on today?",
                None,
            )

        # 1. Exercise Form / Technique Correction (e.g., "كيف أصلح السكوات؟", "Fix squat form")
        form_reply = self._build_form_coaching_reply(user_text, norm_q, lang)
        if form_reply is not None:
            return form_reply

        # 2. Food Replacement query (specific food OR general guide)
        if any(kw in norm_q for kw in ["بديل", "بدائل", "استبدال", "alternative", "alternatives", "replace", "replacement", "substitute", "swap"]):
            clean_food = norm_q
            for w in [
                "بدائل", "بديل", "استبدال", "عايز", "عاوز", "لو سمحت", "عن", "ايه هو", "ما هو",
                "في الفطار", "في الغداء", "في الغدا", "في العشاء", "في العشا", "صحي", "صحيه",
                "الاطعمه", "اطعمه", "اكل", "الوجبات",
                "food", "foods", "healthy", "good", "best", "alternatives", "alternative",
                "replace", "replacement", "substitute", "swap", "for", "of",
            ]:
                clean_food = re.sub(rf"(?:^|[^\w\u0621-\u064A]){re.escape(w)}(?:$|[^\w\u0621-\u064A])", " ", clean_food)
            clean_food = re.sub(r"\s+", " ", clean_food).strip()
            clean_food = re.sub(r"^(?:لل|ولل|وال|فال|بال|ال|ل)\s*", "", clean_food).strip()

            if clean_food and len(clean_food) >= 2:
                alt_res = find_food_alternatives(clean_food, limit=3)
                if not alt_res["found"] and "فراخ" in clean_food:
                    alt_res = find_food_alternatives(clean_food.replace("فراخ", "دجاج"), limit=3)
                if not alt_res["found"] and "رز" in clean_food:
                    alt_res = find_food_alternatives("أرز", limit=3)

                if alt_res["found"]:
                    target = alt_res["target_food"]
                    if lang == "ar":
                        reply_lines = [
                            f"🥗 **بدائل ذكية لـ {target['name_ar']} ({target['name_en']}):**",
                            f"- **الحصة الحالية ({target['serving']}):** {target['calories']} kcal | {target['protein']}g بروتين | {target['carbs']}g كارب | {target['fat']}g دهون\n",
                            "**أفضل البدائل المتوافقة من قاعدة البيانات المصرية:**",
                        ]
                        for item in alt_res["alternatives"]:
                            reply_lines.append(
                                f"🔹 **{item['name_ar']}** ({item['serving']}): "
                                f"{item['calories']} kcal | {item['protein']}g بروتين | {item['carbs']}g كارب | {item['fat']}g دهون"
                            )
                    else:
                        reply_lines = [
                            f"🥗 **Smart Swaps for {target['name_en']} ({target['name_ar']}):**",
                            f"- **Current ({target['serving']}):** {target['calories']} kcal | {target['protein']}g protein | {target['carbs']}g carbs | {target['fat']}g fat\n",
                            "**Closest Nutritional Alternatives:**",
                        ]
                        for item in alt_res["alternatives"]:
                            reply_lines.append(
                                f"🔹 **{item['name_en']}** ({item['serving']}): "
                                f"{item['calories']} kcal | {item['protein']}g P | {item['carbs']}g C | {item['fat']}g F"
                            )
                    return "\n".join(reply_lines), alt_res

            # Generic food alternatives guide (e.g., chip "بدائل الأطعمة" / "Food alternatives")
            protein_swaps = knowledge_base.search_foods("chicken egg cottage tuna", limit=4)
            carb_swaps = knowledge_base.search_foods("oats rice potato", limit=3)
            if lang == "ar":
                lines = ["🥗 **دليل البدائل الذكية من قاعدة البيانات المصرية (لكل 100 جم):**\n", "**1️⃣ بدائل البروتين:**"]
                for f in protein_swaps:
                    lines.append(f"- **{f['name_ar']}**: {f['calories']} kcal | {f['protein']}g بروتين | {f['fat']}g دهون")
                lines.append("\n**2️⃣ بدائل الكاربوهيدرات النظيفة:**")
                for f in carb_swaps:
                    lines.append(f"- **{f['name_ar']}**: {f['calories']} kcal | {f['carbs']}g كارب | {f['protein']}g بروتين")
                lines.append("\n💡 اكتبلي اسم أي أكلة بعينها (مثل: *بديل الفراخ* أو *بديل الشوفان*) وهطلعلك أقرب بديل بدقة!")
            else:
                lines = ["🥗 **Smart Egyptian Food Swaps (per 100 g):**\n", "**1️⃣ Lean Protein Swaps:**"]
                for f in protein_swaps:
                    lines.append(f"- **{f['name_en']}**: {f['calories']} kcal | {f['protein']}g protein | {f['fat']}g fat")
                lines.append("\n**2️⃣ Clean Carb Swaps:**")
                for f in carb_swaps:
                    lines.append(f"- **{f['name_en']}**: {f['calories']} kcal | {f['carbs']}g carbs | {f['protein']}g protein")
                lines.append("\n💡 Ask for any specific food (e.g., *chicken alternative* or *oats replacement*) for an exact macro match!")
            return "\n".join(lines), {"protein_swaps": protein_swaps, "carb_swaps": carb_swaps}

        # 3. Pre-workout / Post-workout / Meal-timing Nutrition (check BEFORE exercise search!)
        is_nutrition_timing = any(
            kw in norm_q
            for kw in [
                "بعد التمرين", "قبل التمرين", "بعد الجيم", "قبل الجيم",
                "فطار", "غدا", "غداء", "عشا", "عشاء", "وجبه", "وجبات", "اكل", "تغذيه",
                "post workout", "post-workout", "pre workout", "pre-workout",
                "after workout", "before workout", "eat", "meal", "meals", "breakfast", "lunch", "dinner",
            ]
        )
        has_specific_food = any(
            re.search(rf"(?:^|[^\w\u0621-\u064A]){re.escape(ft)}", norm_q)
            for ft in [
                "فول", "بيض", "فراخ", "دجاج", "جبن", "قريش", "شوفان", "تونه", "رز", "ارز",
                "بطاطس", "مكرونه", "لحم", "زبادي", "سمك", "موز", "لبن", "عيش",
                "egg", "eggs", "chicken", "cottage", "oats", "tuna", "rice", "potato", "beef", "yogurt", "fish", "banana", "milk",
            ]
        )

        # 3a. Specific food nutrition query (with optional gram scaling)
        if has_specific_food or any(kw in norm_q for kw in ["سعرات", "كالوري", "ماكروز", "calories", "macros", "nutrition"]):
            grams_match = re.search(r"(\d{2,4})\s*(?:جرام|جم|غ|g|grams?)\b", norm_q)
            grams_val = float(grams_match.group(1)) if grams_match else None
            food_matches = knowledge_base.search_foods(query=user_text, limit=3)
            if food_matches:
                return (
                    self._format_foods_response(
                        food_matches,
                        lang,
                        "🥗 **القيم الغذائية المعتمدة من قاعدة البيانات المصرية:**",
                        "🥗 **Verified Nutrition Facts (Egyptian Food Database):**",
                        grams_override=grams_val,
                    ),
                    food_matches,
                )

        # 3b. Meal timing & post/pre-workout nutrition recommendations
        if is_nutrition_timing:
            is_pre = any(k in norm_q for k in ["قبل التمرين", "قبل الجيم", "pre workout", "pre-workout", "before workout"])
            is_breakfast = any(k in norm_q for k in ["فطار", "breakfast"])
            if is_pre:
                picks = knowledge_base.search_foods("oats banana egg", limit=3)
                if lang == "ar":
                    header = "⚡ **أفضل تغذية قبل التمرين (قبلها بـ 60–90 دقيقة):**\nركز على كاربوهيدرات سهلة الهضم للطاقة + بروتين معتدل:"
                else:
                    header = "⚡ **Best Pre-Workout Nutrition (60–90 mins before):**\nFocus on clean carbs for energy + moderate lean protein:"
            elif is_breakfast:
                picks = knowledge_base.search_foods("egg cottage cheese oats fava", limit=4)
                if lang == "ar":
                    header = "☀️ **أفضل خيارات فطار صحي من قاعدة بياناتنا المصرية:**"
                else:
                    header = "☀️ **High-Protein Breakfast Options (Egyptian Food DB):**"
            else:
                picks = knowledge_base.search_foods("chicken breast rice tuna potato cottage", limit=4)
                if lang == "ar":
                    header = (
                        "🍗 **أفضل وجبة بعد التمرين للاستشفاء وبناء العضل:**\n"
                        "اجمع بين **بروتين سريع/عالي الجودة (25–40 جم)** + **كاربوهيدرات لتعويض الجليكوجين**:"
                    )
                else:
                    header = (
                        "🍗 **Best Post-Workout Meal for Recovery & Muscle Growth:**\n"
                        "Combine **25–40g lean protein** + **clean carbs** to restore glycogen:"
                    )
            return self._format_foods_response(picks, lang, header, header), picks

        # 4. Supplements, Hydration, Fat Loss, Bulking, Recovery (Sports Science Knowledge)
        if any(kw in norm_q for kw in ["كرياتين", "creatine"]):
            if lang == "ar":
                return (
                    "💊 **دليل الكرياتين المونوهيدرات (Creatine Monohydrate):**\n"
                    "- **الجرعة اليومية:** **3 إلى 5 جرام يومياً** في أي وقت (ويفضل بعد التمرين أو مع وجبة).\n"
                    "- **لا تحتاج لمرحلة تحميل (Loading):** الاستمرار على 5 جم يومياً يشبع العضلات خلال 3–4 أسابيع.\n"
                    "- **شرب المياه:** احرص على شرب **3–4 لتر ماء يومياً** لدعم الأداء والكلى.\n"
                    "- **الفائدة العلمية:** يرفع قوة التحمل والانفجار العضلي ويزيد الكتلة العضلية الصافية بأمان.",
                    {"topic": "creatine"},
                )
            return (
                "💊 **Creatine Monohydrate Evidence-Based Guide:**\n"
                "- **Daily Dose:** **3–5 g per day**, every day (even on rest days).\n"
                "- **Timing:** Post-workout or with any meal works great; consistency matters more than timing.\n"
                "- **No loading needed:** 5 g/day saturates muscle stores in ~3–4 weeks.\n"
                "- **Hydration:** Drink **3–4 L of water daily** for best performance.",
                {"topic": "creatine"},
            )

        if any(kw in norm_q for kw in ["واي", "whey", "مكمل", "supplement", "supplements", "كافيين", "caffeine"]):
            if lang == "ar":
                return (
                    "🥤 **نصائح المكملات الرياضية الأساسية (ACSM / ISSN):**\n"
                    "- **الواي بروتين (Whey):** مجرد مكمل عملي لو مش قادر تكمل احتياجك من البروتين (1.6–2.2 جم/كجم) من الأكل الطبيعي.\n"
                    "- **الكرياتين مونوهيدرات:** 5 جم يومياً لزيادة القوة والاستشفاء.\n"
                    "- **الكافيين (قبل التمرين بـ 30–45 دقيقة):** 3–6 مجم/كجم أو فنجان قهوة لتحسين التركيز والطاقة.\n"
                    "- **الأساس أولاً:** المكملات تمثل 5% فقط؛ الـ 95% هي السعرات المضبوطة، النوم، والتمرين المنتظم.",
                    {"topic": "supplements"},
                )
            return (
                "🥤 **Evidence-Based Supplement Essentials (ISSN):**\n"
                "- **Whey Protein:** Convenient way to hit **1.6–2.2 g/kg** daily protein when whole food falls short.\n"
                "- **Creatine Monohydrate:** **3–5 g daily** for strength, power, and lean mass.\n"
                "- **Caffeine:** 150–250 mg (or black coffee) 30–45 min pre-workout for focus and output.\n"
                "- **Food First:** Supplements are the final 5%; calories, protein, sleep, and progressive overload do the heavy lifting.",
                {"topic": "supplements"},
            )

        if any(kw in norm_q for kw in ["مياه", "ماء", "مايه", "ميه", "water", "hydration"]):
            if lang == "ar":
                return (
                    "💧 **احتياجك اليومي من المياه:**\n"
                    "- **المعادلة العملية:** حوالي **35 إلى 40 مل لكل كجم** من وزن جسمك (يعني لوزن 80 كجم ≈ **2.8 إلى 3.2 لتر يومياً**).\n"
                    "- **أثناء التمرين:** أضف **500–750 مل** لتعويض العرق.\n"
                    "- **مؤشر الترطيب الجيد:** لون بول فاتح وطاقة مستقرة طوال التمرين.",
                    {"topic": "hydration"},
                )
            return (
                "💧 **Daily Hydration Guide:**\n"
                "- **Baseline:** **35–40 ml per kg** of body weight (e.g., ~2.8–3.2 L/day for 80 kg).\n"
                "- **During Training:** Add **500–750 ml** to replace sweat losses.\n"
                "- **Quick Check:** Pale-yellow urine indicates proper hydration.",
                {"topic": "hydration"},
            )

        has_exercise_kw = _has_exercise_keywords(norm_q)
        if any(kw in norm_q for kw in ["اخس", "تنشيف", "تخسيس", "انشف", "حرق دهون", "lose weight", "fat loss", "lose fat", "cut", "cutting"]) and not has_exercise_kw:
            if lang == "ar":
                return (
                    "🔥 **خطة التنشيف وحرق الدهون العلمية (بدون خسارة عضل):**\n"
                    "1. **عجز السعرات:** قلل **300–500 سعرة** تحت احتياج الثبات (TDEE) لنزول صحي 0.5–0.8 كجم أسبوعياً.\n"
                    "2. **بروتين عالٍ:** حافظ على **1.8–2.2 جم بروتين/كجم** لحماية العضلات وزيادة الشبع (مثل صدور الدجاج، الجبنة القريش، البيض).\n"
                    "3. **تمارين المقاومة:** استمر في التمرين 3–5 أيام أسبوعياً مع الحفاظ على الأوزان.\n"
                    "4. **الحركة اليومية:** استهدف **8,000–10,000 خطوة** يومياً + نوم **7–8 ساعات**.\n\n"
                    "💡 ابعتلي وزنك وطولك وسنك ونوعك وهحسبلك سعرات التنشيف والماكروز فوراً!",
                    {"topic": "fat_loss"},
                )
            return (
                "🔥 **Science-Based Fat Loss Blueprint (Keep Muscle, Lose Fat):**\n"
                "1. **Calorie Deficit:** Eat **300–500 kcal below TDEE** (~20% deficit) for steady 0.5 kg/week loss.\n"
                "2. **High Protein:** Target **1.8–2.2 g/kg** body weight to preserve muscle and stay full.\n"
                "3. **Lift Heavy:** Keep resistance training 3–5 days/week to signal muscle retention.\n"
                "4. **NEAT & Sleep:** Aim for **8,000–10,000 daily steps** and **7–9 hours of sleep**.\n\n"
                "💡 Share your weight, height, age, and sex—or tap *Daily calories?*—for your exact numbers!",
                {"topic": "fat_loss"},
            )

        if any(kw in norm_q for kw in ["اضخم", "تضخيم", "بناء عضل", "زياده وزن", "bulk", "bulking", "build muscle", "gain weight", "hypertrophy"]) and not has_exercise_kw:
            if lang == "ar":
                return (
                    "💪 **خطة التضخيم النظيف وبناء العضلات (Lean Bulk):**\n"
                    "1. **فائض سعرات محسوب:** أضف **+10% إلى +15%** (+250 إلى +350 سعرة) فوق احتياج الثبات لتقليل تراكم الدهون.\n"
                    "2. **البروتين والكارب:** بروتين **1.6–2.2 جم/كجم** مع كارب كافٍ (شوفان، أرز، بطاطس) لرفع طاقة التمرين.\n"
                    "3. **الحمل الزائد التدريجي (Progressive Overload):** زوّد الوزن أو التكرارات تدريجياً كل أسبوعين.\n"
                    "4. **الاستشفاء:** نم **7–9 ساعات** يومياً لأن البناء العضلي يحدث أثناء الراحة.",
                    {"topic": "bulking"},
                )
            return (
                "💪 **Lean Muscle Building Blueprint:**\n"
                "1. **Controlled Surplus:** Eat **+10% to +15%** (~250–350 kcal) above TDEE to build muscle without excess fat.\n"
                "2. **Fuel & Protein:** Hit **1.6–2.2 g/kg** protein and prioritize quality carbs around workouts.\n"
                "3. **Progressive Overload:** Track lifts and gradually add weight, reps, or cleaner control.\n"
                "4. **Recovery:** Sleep **7–9 hours** nightly—muscle grows during recovery.",
                {"topic": "bulking"},
            )

        if any(kw in norm_q for kw in ["نوم", "استشفاء", "اصابه", "الم", "sleep", "recovery", "sore", "injury", "pain"]):
            if lang == "ar":
                return (
                    "🛌 **نصائح الاستشفاء وتفادي الإصابات:**\n"
                    "- **النوم:** **7–9 ساعات** يومياً ترفع هرمون النمو وتُسرّع استشفاء الألياف العضلية.\n"
                    "- **الإحماء:** 5–10 دقائق إحماء ديناميكي قبل الأوزان الثقيلة.\n"
                    "- **الألم الحاد vs ألم التمرين (DOMS):** لو في ألم مفصلي حاد (ركبة، كتف، أسفل ظهر)، أوقف التمرين فوراً واستشر طبيباً أو أخصائي علاج طبيعي.",
                    {"topic": "recovery"},
                )
            return (
                "🛌 **Recovery & Injury Prevention Guide:**\n"
                "- **Sleep:** **7–9 hours** nightly is the #1 recovery driver for strength and muscle repair.\n"
                "- **Warm-up:** Spend 5–10 minutes on dynamic mobility and light ramp-up sets.\n"
                "- **Soreness vs Pain:** Mild muscle soreness (DOMS) is normal; sharp joint pain means stop immediately and consult a healthcare professional.",
                {"topic": "recovery"},
            )

        # 5. Home Workouts & Splits (strictly isolated)
        if knowledge_base.is_home_query(user_text):
            if any(kw in norm_q for kw in ["جدول", "سبليت", "ايام", "split", "ppl", "full body", "schedule", "plan"]):
                days_match = re.search(r"(\d)\s*(?:ايام|أيام|يوم|days)", norm_q)
                req_days = int(days_match.group(1)) if days_match else (session.state.get("training_days") or 4)
                req_days = max(2, min(6, req_days))
                home_splits = knowledge_base.get_home_splits(days_per_week=req_days)
                if home_splits:
                    header = (
                        f"🏠 **جدول التمارين المنزلية المعتمد ({req_days} أيام — {home_splits[0]['split_type']}):**\n"
                        if lang == "ar"
                        else f"🏠 **Home Workout Schedule ({req_days} days — {home_splits[0]['split_type']}):**\n"
                    )
                    lines = [header]
                    for s in home_splits:
                        lines.append(f"🔹 **{s['day_name']}**: {s['exercises']}")
                    return "\n".join(lines), home_splits

            home_matches = knowledge_base.search_home_exercises(query=user_text, limit=4)
            if home_matches:
                reply_lines = [
                    "🏠 **أفضل التمارين المنزلية المقترحة (بدون خلط مع الجيم):**\n"
                    if lang == "ar"
                    else "🏠 **Recommended Home Exercises (Bodyweight / Minimal Equipment):**\n"
                ]
                for ex in home_matches:
                    if lang == "ar":
                        reply_lines.append(
                            f"🏡 **{ex.get('name_ar', '')}** ({ex.get('name_en', '')}):\n"
                            f"- **العضلة المستهدفة:** {ex.get('muscle_ar', '')} ({ex.get('primary_muscles', '')})\n"
                            f"- **الأداة:** {ex.get('equipment', '')}\n"
                            f"- 📌 **إرشادات الأداء:** {ex.get('importance_focus', '')}\n"
                        )
                    else:
                        reply_lines.append(
                            f"🏡 **{ex.get('name_en', '')}** ({ex.get('primary_muscles', '')}):\n"
                            f"- **Equipment:** {ex.get('equipment', '')} | **Level:** {ex.get('level', '')}\n"
                        )
                return "\n".join(reply_lines), home_matches

        # 6. Training Splits query (Gym)
        if any(kw in norm_q for kw in ["جدول", "سبليت", "split", "ايام تمرين", "ppl", "upper lower", "full body", "program", "routine", "schedule"]):
            days_match = re.search(r"(\d)\s*(?:ايام|أيام|يوم|days)", norm_q)
            req_days = int(days_match.group(1)) if days_match else (session.state.get("training_days") or 4)
            req_days = max(2, min(5, req_days))
            splits = knowledge_base.get_training_splits(days_per_week=req_days)
            if splits:
                split_summary = [
                    f"📋 **جدول التدريب المعتمد ({req_days} أيام — NSCA / ACSM):**\n"
                    if lang == "ar"
                    else f"📋 **Recommended Gym Training Split ({req_days} days/week — NSCA / ACSM):**\n"
                ]
                for s in splits[:4]:
                    if lang == "ar":
                        split_summary.append(
                            f"🔹 **{s.get('day_name', '')}** ({s.get('split_type', '')}):\n"
                            f"  - العضلات المستهدفة: {s.get('muscle_groups_targeted', '')}\n"
                            f"  - التمارين: {s.get('exercises_per_day', '')} | المجموعات: {s.get('sets_per_exercise', '')} ({s.get('reps_range', '')} تكرار) | الراحة: {s.get('rest_seconds', '60-90')} ث"
                        )
                    else:
                        split_summary.append(
                            f"🔹 **{s.get('day_name', '')}** ({s.get('split_type', '')}):\n"
                            f"  - Targets: {s.get('muscle_groups_targeted', '')}\n"
                            f"  - Volume: {s.get('exercises_per_day', '')} exercises · {s.get('sets_per_exercise', '')} sets × {s.get('reps_range', '')} reps · Rest {s.get('rest_seconds', '60-90')}s"
                        )
                return "\n".join(split_summary), splits

        # 7. Gym Exercises query (AR + EN)
        exercise_matches = knowledge_base.search_exercises(query=user_text, limit=4)
        if exercise_matches and any(
            kw in norm_q
            for kw in [
                "تمرين", "تمارين", "عضلة", "عضلات", "صدر", "ظهر", "ضهر", "كتف", "اكتاف",
                "باي", "تراي", "ارجل", "رجل", "سكوات", "بنش", "عقله", "ديدلفت", "بطن",
                "workout", "exercise", "exercises", "muscle", "chest", "back", "shoulder",
                "shoulders", "bicep", "biceps", "tricep", "triceps", "leg", "legs",
                "squat", "bench", "deadlift", "curl", "press", "abs", "core", "push", "pull",
            ]
        ):
            reply_lines = [
                "💪 **أفضل التمارين المقترحة من قاعدة بيانات الجيم المعتمدة:**\n"
                if lang == "ar"
                else "💪 **Top Recommended Exercises (Verified Gym Database):**\n"
            ]
            for ex in exercise_matches:
                if lang == "ar":
                    reply_lines.append(
                        f"🏋️ **{ex.get('name_ar', '')}** ({ex.get('name_en', '')}):\n"
                        f"- **العضلة المستهدفة:** {ex.get('primary_muscles', '')}\n"
                        f"- **الأداة:** {ex.get('equipment', '')} | **المستوى:** {ex.get('level', '')}\n"
                        f"- 📌 **التكنيك والسلامة:** {ex.get('importance_focus', 'اهتم بالتحكم بالأوزان والمدى الحركي الكامل.')}\n"
                    )
                else:
                    reply_lines.append(
                        f"🏋️ **{ex.get('name_en', '')}** ({ex.get('name_ar', '')}):\n"
                        f"- **Primary Muscle:** {ex.get('primary_muscles', '')} | **Focus:** {ex.get('sub_focus', '')}\n"
                        f"- **Equipment:** {ex.get('equipment', '')} | **Level:** {ex.get('level', '')}\n"
                    )
            return "\n".join(reply_lines), exercise_matches

        # 8. Smart Joint Fuzzy Search fallback across foods & exercises
        if exercise_matches and any(k in norm_q for k in ["train", "lift", "gym", "جيم", "حديد"]):
            return self._generate_deterministic_rag_response(f"تمرين {user_text}", session, lang)

        food_fallback = knowledge_base.search_foods(query=user_text, limit=3)
        if food_fallback and len(norm_q.split()) <= 4 and any(
            t in normalize_arabic(food_fallback[0]["name_ar"]) or t in food_fallback[0]["name_en"].lower()
            for t in norm_q.split()
            if len(t) > 2
        ):
            return (
                self._format_foods_response(
                    food_fallback,
                    lang,
                    "🥗 **القيم الغذائية المعتمدة من قاعدة البيانات المصرية:**",
                    "🥗 **Verified Nutrition Facts:**",
                ),
                food_fallback,
            )

        # 9. General Fitness Science Help
        if lang == "ar":
            return (
                "أهلاً بك يا بطل! 🌟 أنا تحت أمرك للإجابة عن كل ما يخص خطتك الرياضية والغذائية.\n\n"
                "جرب تسألني مباشرة عن:\n"
                "- 🎯 **حساب سعراتك:** *احسب سعراتي وزني 80 طولي 178 عمري 24 ذكر هدف تنشيف*\n"
                "- 🥗 **التغذية والبدائل:** *بديل الفراخ* أو *ايه احسن اكل بعد التمرين؟* أو *سعرات البيض*\n"
                "- 🏋️ **التمارين والتكنيك:** *اقترح تمرين صدر* أو *كيف أصلح السكوات؟* أو *جدول 4 أيام*\n"
                "- 💊 **المكملات والتنشيف:** *امتى اخد كرياتين؟* أو *ازاي اخس؟*",
                None,
            )
        return (
            "I'm ready to help with your training and nutrition! 🌟 Try asking:\n\n"
            "- 🎯 **Calories & Macros:** *Daily calories: 80 kg, 178 cm, 24 yo, male, cutting*\n"
            "- 🥗 **Nutrition & Swaps:** *How many calories in eggs?*, *Post-workout meal*, or *Food alternatives*\n"
            "- 🏋️ **Workouts & Form:** *Chest workout*, *Fix squat form*, or *4 day workout split*\n"
            "- 💊 **Supplements & Goals:** *When should I take creatine?* or *How to lose fat?*",
            None,
        )


# Global default chatbot engine (lazy: built on first use, not at import)
_default_chatbot_engine: Optional[ChatbotEngine] = None


def get_default_chatbot_engine() -> ChatbotEngine:
    global _default_chatbot_engine
    if _default_chatbot_engine is None:
        _default_chatbot_engine = ChatbotEngine()
    return _default_chatbot_engine


class _LazyChatbotEngine:
    def __getattr__(self, name):
        return getattr(get_default_chatbot_engine(), name)


default_chatbot_engine = _LazyChatbotEngine()  # type: ignore[assignment]
