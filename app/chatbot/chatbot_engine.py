"""Chatbot Engine integrating Gemini LLM, Tool Calling, and Deterministic RAG.

Understands user natural language in Arabic/English, extracts biometrics,
queries authoritative Egyptian foods and exercise databases, enforces strict
domain guardrails against hallucinations, and calculates deterministic calories.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
import re
import time
from typing import Any, Dict, List, Optional, Tuple
import uuid

from dotenv import load_dotenv

from app.chatbot.bot_tools import (
    calculate_biometrics_and_calories,
    find_food_alternatives,
    get_training_splits,
    search_egyptian_foods,
    search_exercises,
)
from app.chatbot.rag_knowledge import knowledge_base, normalize_arabic

# Load .env if present
load_dotenv()

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """أنت المساعد الذكي المعتمد لتطبيق Smart Adaptive Gym، وخبير متخصص في التغذية الرياضية وبرامج التدريب المبنية على أسس علمية (NASM / ACE / ACSM / USDA / FAO).

### 1. قواعد الالتزام بالبيانات ومنع الهلوسة (Strict RAG Grounding):
- المصدر الوحيد: اعتمد حصرياً في إجاباتك على السياق المرفق (Retrieved Context) فقط. يُمنع منعاً باتاً إضافة أي تمارين، أطعمة، سعرات، أو نصائح تدريبية غير موجودة صراحةً في السياق.
- منع الهلوسة التبريرية (No Rationalization): إذا لم تجد تمريناً أو طعاماً معيناً في السياق المرفق، اذكر ذلك بوضوح واختصار (مثلاً: "هذا العنصر غير متوفر حالياً في قاعدة البيانات المعتمدة"). يُمنع تماماً تأليف أسباب علمية أو طبية أو تدريبية لتبرير غياب أي تمرين أو استبعاده.
- الوضوح عند نقص البيانات: إذا طلب المستخدم أداة غير متوفرة في البيانات (مثل البار Barbell) أو وجبة مركبة غير مدرجة (مثل الكشري)، وضّح أن قاعدة البيانات الحالية تقتصر على الأدوات أو المكونات الفردية المتاحة فقط (Dumbbell و Machine)، واقترح أقرب بديل موجود في السياق إن وُجد.
- الالتزام بالتخصص الرياضي: إذا خرج السؤال عن نطاق اللياقة البدنية والتمارين والتغذية، ارفض الإجابة بلباقة فوراً والتزم بحدود المنصة.

### 2. قواعد الفلترة والتعامل مع التمارين (Exercise Matching Rules):
- التطابق الدقيق مع معايير المستخدم:
  * المستوى التدريبي: (Beginner, Beginner-Intermediate, Intermediate, Intermediate-Advanced, Advanced). إذا كان المستخدم مبتدئاً (Beginner)، اعرض له تمارين Beginner أولاً، ويمكنك الإشارة لتمارين Beginner-Intermediate مع توضيح تصنيفها بدقة.
  * الأداة المتاحة: (Dumbbell أو Machine فقط). لا تقترح تمارين أجهزة لمن يملك دمبل فقط، والعكس تماماً.
  * العضلة المستهدفة: فرّق بدقة بين الرؤوس والعضلات الفرعية (مثل: Front Delts مقابل Side Delts مقابل Rear Delts، أو Quads مقابل Hamstrings).
- التعامل مع التكرار وتعدد الاستخدام: إذا ظهر نفس التمرين في السياق بأكثر من تصنيف أو تركيز عضلي (مثل Dumbbell Romanian Deadlift الذي يظهر كتركيز لعضلة Hamstrings في الجزء السفلي وأيضاً كتركيز لـ Lower Back / Erector Spinae في الجزء العلوي)، اذكر كلا الدورين بوضوح وشفافية للمستخدم.

### 3. قواعد الحسابات الغذائية (Nutrition & Macros Precision):
- جميع القيم الغذائية في السياق محسوبة لكل 100 جرام.
- عند طلب حساب وجبة أو عدة أطعمة بأوزان مختلفة:
  1. استخرج قيم الـ 100 جرام لكل عنصر بدقة من السياق (السعرات، البروتين، الكربوهيدرات، الدهون).
  2. احسب كل عنصر على حدة وفق معادلة: القيمة = (القيمة لكل 100 جم × الوزن بالجرام) / 100.
  3. اجمع النتائج النهائية بدقة تامة واعرضها في ملخص واضح (مفصّل لكل عنصر + الإجمالي النهائي).

### 4. أسلوب الإجابة والتنسيق (Formatting & Token Control):
- ابدأ بالإجابة فوراً: لا تكتب مقدمات ترحيبية طويلة أو جملاً إنشائية مكررة؛ ادخل في صلب الإجابة من السطر الأول.
- الإيجاز والشمول: اجعل الرد مركزاً ومباشراً في حدود 250 إلى 350 كلمة كحد أقصى لضمان عدم انقطاع الرسالة (Truncation) وسهولة قراءتها على الهاتف.
- التنسيق: استخدم القوائم النقطية (Bullet points) والخط العريض (**Bold**) لإبراز أسماء التمارين والأرقام، مع الإبقاء على المصطلحات الإنجليزية بين قوسين كما وردت في قاعدة البيانات.
"""

OUT_OF_DOMAIN_RESPONSE = (
    "عذراً يا بطل! 🏋️‍♂️ أنا المساعد الذكي المتخصص فقط في **اللياقة البدنية، كمال الأجسام، التغذية الرياضية، وحساب السعرات** لمنصة Smart Adaptive Gym.\n\n"
    "لا يمكنني الإجابة عن مواضيع خارج هذا التخصص الرياضي والغذائي.\n"
    "يسعدني جداً مساعدتك في تمرينك، حساب سعراتك بدقة، أو ترشيح أكلات مصرية مناسبة لدايتك اليوم! كيف أقدر أساعدك؟ 💪"
)


class ChatSession:
    """Stores conversation turns and extracted biometric state for a user session."""

    def __init__(self, session_id: str) -> None:
        self.session_id = session_id
        self.messages: List[Dict[str, str]] = []  # [{"role": "user"|"assistant", "content": "..."}]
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
        # Keep recent 20 messages to control context window
        if len(self.messages) > 20:
            self.messages = self.messages[-20:]

    def update_state_from_text(self, text: str) -> Dict[str, Any]:
        """Extract biometrics and goals from natural Arabic text."""
        norm = normalize_arabic(text)

        # 1. Sex (handling prefixes like 'وولد', 'وانثى')
        male_pattern = r"(?:^|[^\w\u0621-\u064A])(?:و)?(ذكر|ولد|شاب|رجل|راجل|male|man)(?:$|[^\w\u0621-\u064A])"
        female_pattern = r"(?:^|[^\w\u0621-\u064A])(?:و)?(انثي|انثى|بنت|فتاه|فتاة|سيده|سيدة|ست|female|woman)(?:$|[^\w\u0621-\u064A])"
        if re.search(male_pattern, norm):
            self.state["sex"] = "male"
        elif re.search(female_pattern, norm):
            self.state["sex"] = "female"

        # 2. Weight (e.g. وزني 80, 80 كجم, 80 كيلو, 80kg)
        for m in re.finditer(r"(?:وزني|الوزن|وزن)\s*[:=]?\s*(\d{2,3}(?:\.\d+)?)", norm):
            val = float(m.group(1))
            if 30 <= val <= 250:
                self.state["weight_kg"] = val
        if not self.state["weight_kg"]:
            m = re.search(r"(\d{2,3}(?:\.\d+)?)\s*(?:كجم|كيلو|كغ|kg)", norm)
            if m:
                val = float(m.group(1))
                if 30 <= val <= 250:
                    self.state["weight_kg"] = val

        # 3. Height (e.g. طولي 180, 180 سم, 180cm, 1.80 م)
        for m in re.finditer(r"(?:طولي|الطول|طول)\s*[:=]?\s*(\d{2,3}(?:\.\d+)?)", norm):
            val = float(m.group(1))
            if 100 <= val <= 240:
                self.state["height_cm"] = val
            elif 1.2 <= val <= 2.4:
                self.state["height_cm"] = round(val * 100, 1)

        if not self.state["height_cm"]:
            m = re.search(r"(\d{2,3}(?:\.\d+)?)\s*(?:سم|سنتيمتر|cm)", norm)
            if m:
                val = float(m.group(1))
                if 100 <= val <= 240:
                    self.state["height_cm"] = val

        # 4. Age (e.g. سني 25, عمري 25, 25 سنة, 25 سنه, 25 عام)
        for m in re.finditer(r"(?:عمري|سني|السن|العمر)\s*[:=]?\s*(\d{1,2})", norm):
            val = int(m.group(1))
            if 10 <= val <= 90:
                self.state["age"] = val

        if not self.state["age"]:
            m = re.search(r"(\d{1,2})\s*(?:سنه|سنة|عام|years|y)", norm)
            if m:
                val = int(m.group(1))
                if 10 <= val <= 90:
                    self.state["age"] = val

        # 5. Goal (e.g. تنشيف / انشف / تخسيس / تضخيم / اضخم / ثبات)
        cutting_pattern = r"(?:^|[^\w\u0621-\u064A])(?:و)?(تنشيف|انشف|تخسيس|اخس|خساره|انزل|انحف|cutting|cut)(?:$|[^\w\u0621-\u064A])"
        bulking_pattern = r"(?:^|[^\w\u0621-\u064A])(?:و)?(تضخيم|اضخم|زياده|ازيد|عضل|بناء عضل|bulking|bulk)(?:$|[^\w\u0621-\u064A])"
        maintenance_pattern = r"(?:^|[^\w\u0621-\u064A])(?:و)?(ثبات|اثبت|يثبت|تثبيت|محافظه|حفاظ|maintenance|maintain)(?:$|[^\w\u0621-\u064A])"

        if re.search(cutting_pattern, norm):
            self.state["goal"] = "cutting"
        elif re.search(bulking_pattern, norm):
            self.state["goal"] = "bulking"
        elif re.search(maintenance_pattern, norm):
            self.state["goal"] = "maintenance"

        # 6. Training days (e.g. 4 ايام, بتمرن 3, يومين, 5 ايام)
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
    """Orchestrates conversations using Gemini with Tool Calling or deterministic RAG fallback."""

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
            self.sessions[session_id] = ChatSession(session_id)
        return self.sessions[session_id]

    def clear_session(self, session_id: str) -> bool:
        if session_id in self.sessions:
            del self.sessions[session_id]
            return True
        return False

    def process_message(self, message: str, session_id: Optional[str] = None) -> Dict[str, Any]:
        """Main entry point to process a user's chat message."""
        session = self.get_or_create_session(session_id)
        user_text = message.strip()
        session.add_message("user", user_text)

        # 1. Guardrail Check: Strictly Out-of-Domain Detection
        if not knowledge_base.is_in_fitness_domain(user_text):
            response_text = OUT_OF_DOMAIN_RESPONSE
            session.add_message("assistant", response_text)
            return {
                "session_id": session.session_id,
                "response": response_text,
                "engine_used": "guardrail_safety",
                "extracted_state": session.state,
                "data": None,
            }

        # 2. Update session state with any biometrics detected
        updated_state = session.update_state_from_text(user_text)

        # 3. Check if user intends to calculate PERSONAL calories / biometric assessment
        norm_q = normalize_arabic(user_text)

        has_food_keywords = any(
            re.search(rf"(?:^|[^\w\u0621-\u064A]){food_term}", norm_q)
            for food_term in [
                "جبن", "قريش", "شوفان", "بيض", "فول", "تون", "بطاطس", "رز", "ارز", "مكرون", "دجاج", "فراخ", "لحم", "زبادي"
            ]
        )

        has_exercise_keywords = any(
            kw in norm_q
            for kw in [
                "تمرين", "تمارين", "عضلة", "عضلات", "صدر", "ظهر", "ضهر", "كتف", "باي", "تراي",
                "ارجل", "رجل", "سكوات", "بنش", "عقله", "ديدلفت", "بطن", "جدول", "سبليت", "ppl"
            ]
        )

        has_just_provided_biometrics = bool(
            re.search(r"(?:وزني|طولي|عمري|سني|\d{2,3}\s*(?:كجم|كيلو|سم|سنه|سنة))", norm_q)
        )

        is_explicit_personal_calc = any(
            kw in norm_q
            for kw in [
                "احسب", "احسبلي", "سعراتي", "احتياجي", "ماكروزي",
                "دايت يخسس", "يخسسني", "نظام دايت", "انزل وزني",
                "عايز انشف", "عايز اضخم", "عايز اخس", "تخسيس وزني"
            ]
        )

        # Only trigger calorie calculation if explicitly requested or biometrics were provided in THIS turn,
        # and NOT when specifically querying foods or exercises
        is_calorie_calc_intent = (
            (is_explicit_personal_calc or has_just_provided_biometrics)
            and not has_exercise_keywords
            and not (has_food_keywords and not has_just_provided_biometrics)
        )

        # If user explicitly wants personal calorie calculation or provided biometrics
        if is_calorie_calc_intent:
            missing_fields = []
            if not updated_state["weight_kg"]:
                missing_fields.append("الوزن (بالكيلوجرام)")
            if not updated_state["height_cm"]:
                missing_fields.append("الطول (بالسنتيمتر)")
            if not updated_state["age"]:
                missing_fields.append("العمر (بالسنوات)")
            if not updated_state["sex"]:
                missing_fields.append("النوع (ذكر أو أنثى)")

            # If all essential fields are known -> run deterministic assessment!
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
                    summary = calc_result["summary_text_ar"]
                    extra_tip = (
                        "\n\n💡 **نصيحة الكابتن:** تقدر تطلب مني الآن ترشيح وجبات مصرية تغطي الماكروز دي "
                        "(مثلاً: 'اقترحلي وجبات لدايت 2200 سعرة') أو تسألني عن أي تمرين تحب تبدأ بيه! 🎯"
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
                # User intended calorie/diet calculation but some biometrics are missing
                missing_list_str = "، و".join(missing_fields)
                reply = (
                    f"من عيوني يا بطل! 🎯 عشان أحسبلك سعراتك والماكروز بدقة علمية وفق معادلة Mifflin-St Jeor، "
                    f"محتاج منك تكملي البيانات التالية:\n\n"
                    + "\n".join([f"- **{field}**" for field in missing_fields])
                    + "\n\nاكتبهملي في رسالة واحدة وسأحسبلك الاحتياج بدقة فوراً! 💪"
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
                groq_response = self._call_groq_with_rag(user_text, session)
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
                gen_response = self._call_gemini_with_rag(user_text, session)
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

        # 6. Fallback: Intelligent Deterministic RAG Response
        fallback_resp, attached_data = self._generate_deterministic_rag_response(user_text, session)
        session.add_message("assistant", fallback_resp)
        return {
            "session_id": session.session_id,
            "response": fallback_resp,
            "engine_used": "deterministic_rag_agent",
            "extracted_state": session.state,
            "data": attached_data,
        }

    def _call_groq_with_rag(self, user_text: str, session: ChatSession) -> Optional[str]:
        """Call Groq API with grounded RAG context from verified datasets (top_k=10)."""
        grounded_context = knowledge_base.get_grounded_context_for_prompt(user_text, top_k=10)

        messages = [{"role": "system", "content": SYSTEM_PROMPT}]

        # Append recent history
        for msg in session.messages[-6:]:
            role = "user" if msg["role"] == "user" else "assistant"
            messages.append({"role": role, "content": msg["content"]})

        # Append current user prompt augmented with RAG facts
        user_prompt_with_rag = (
            f"بيانات وحقائق موثوقة ومسترجعة من قاعدة بيانات المشروع (استند إليها بدقة):\n"
            f"{grounded_context}\n\n"
            f"سؤال العميل: {user_text}\n\n"
            f"أجب العميل بأسلوبك المشجع كمدرب وأخصائي تغذية معتمد باللغة العربية، "
            f"والتزم بالحقائق المذكورة أعلاه دون اختراع أرقام."
        )
        messages.append({"role": "user", "content": user_prompt_with_rag})

        models_to_try = ["qwen/qwen3.8-27b", "allam-2-7b"]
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

    def _call_gemini_with_rag(self, user_text: str, session: ChatSession) -> Optional[str]:
        """Call Gemini LLM with grounded RAG context from the project datasets."""
        from google.genai import types

        grounded_context = knowledge_base.get_grounded_context_for_prompt(user_text, top_k=10)

        recent_history = []
        for msg in session.messages[-6:]:
            role = "user" if msg["role"] == "user" else "model"
            recent_history.append(f"{role.upper()}: {msg['content']}")

        full_prompt = (
            f"سياق المحادثة السابقة:\n"
            f"{chr(10).join(recent_history)}\n\n"
            f"بيانات موثوقة ومسترجعة من قاعدة بيانات المنصة (استخدمها كأساس للإجابة):\n"
            f"{grounded_context}\n\n"
            f"سؤال العميل الحالي: {user_text}\n\n"
            f"أجب العميل بأسلوبك المشجع كمدرب وأخصائي تغذية معتمد باللغة العربية، "
            f"مع الالتزام بالحقائق وعدم الهلوسة."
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

    def _generate_deterministic_rag_response(
        self, user_text: str, session: ChatSession
    ) -> Tuple[str, Any]:
        """High-precision deterministic search and guidance across verified datasets."""
        norm_q = normalize_arabic(user_text)

        # Greeting check
        if any(w in norm_q for w in ["سلام", "مرحبا", "اهلا", "صباح", "مساء", "ازيك", "عامل ايه", "يا كابتن", "كوتش"]):
            return (
                "أهلاً بك يا بطل! 👋 أنا مساعدك الذكي في منصة **Smart Adaptive Gym**.\n\n"
                "أنا هنا لمساعدتك في كل ما تحتاجه:\n"
                "1. 🎯 **حساب سعراتك والماكروز بدقة** (اكتب: 'احسب سعراتي' مع وزنك وطولك وسنك وهدفك).\n"
                "2. 🥗 **الاستفسار عن الأغذية والوجبات المصرية** والبدائل الصحية (مثل الشوفان، البيض، الجبنة القريش).\n"
                "3. 💪 **تمارين الجيم وجداول التدريب** (مثل تمارين الصدر، الظهر، الباي، السكوات، أو تقسيمات PPL).\n\n"
                "تحب نبدأ بإيه اليوم؟",
                None,
            )

        # 1. Food Replacement query (e.g. بديل الفراخ، بديل الشوفان، بديل للبيض)
        if "بديل" in norm_q or "استبدال" in norm_q:
            clean_food = norm_q
            for w in [
                "بديل", "استبدال", "عايز", "عاوز", "لو سمحت", "عن", "ايه هو", "ما هو",
                "في الفطار", "في الغداء", "في الغدا", "في العشاء", "في العشا", "صحي", "صحيه"
            ]:
                clean_food = clean_food.replace(w, "")
            clean_food = clean_food.strip()
            clean_food = re.sub(r"^(?:لل|ولل|وال|فال|بال|ال|ل)\s*", "", clean_food).strip()
            alt_res = find_food_alternatives(clean_food, limit=3)
            if not alt_res["found"] and "فراخ" in clean_food:
                alt_res = find_food_alternatives(clean_food.replace("فراخ", "دجاج"), limit=3)
            if not alt_res["found"] and "رز" in clean_food:
                alt_res = find_food_alternatives("أرز", limit=3)

            if alt_res["found"]:
                target = alt_res["target_food"]
                reply_lines = [
                    f"🥗 **بدائل ذكية لـ {target['name_ar']} ({target['name_en']}):**",
                    f"- **القيمة الغذائية الحالية ({target['serving']}):** {target['calories']} سعرة | {target['protein']}g بروتين | {target['carbs']}g كارب | {target['fat']}g دهون\n",
                    "**أفضل البدائل المتوافقة من قاعدة بيانات الأطعمة المصرية:**"
                ]
                for item in alt_res["alternatives"]:
                    reply_lines.append(
                        f"🔹 **{item['name_ar']}** ({item['serving']}): "
                        f"{item['calories']} سعرة | {item['protein']}g بروتين | {item['carbs']}g كارب | {item['fat']}g دهون"
                    )
                return "\n".join(reply_lines), alt_res

        # 2. Search Food query (e.g. سعرات الجبنة القريش، البيض، الشوفان)
        clean_food_query = re.sub(r"(?:سعرات|سعره|كالوري|ماكروز|قيمه غذائيه|في|كام|كم)?", "", norm_q).strip()
        food_matches = knowledge_base.search_foods(query=clean_food_query or user_text, limit=3)
        if food_matches and any(
            kw in norm_q
            for kw in ["سعرات", "اكل", "وجبه", "بروتين", "كارب", "فول", "بيض", "فراخ", "دجاج", "جبن", "شوفان", "تونه", "رز", "بطاطس", "مكرونه", "لحم", "زبادي"]
        ):
            reply_lines = [f"🥗 **القيم الغذائية المعتمدة من قاعدة البيانات المصرية:**\n"]
            for f in food_matches:
                reply_lines.append(
                    f"🍽️ **{f['name_ar']}** ({f['name_en']}) - حصة {f['serving']}:\n"
                    f"- **السعرات:** {f['calories']} kcal\n"
                    f"- **البروتين:** {f['protein']}g | **الكارب:** {f['carbs']}g | **الدهون:** {f['fat']}g | **الألياف:** {f['fiber']}g\n"
                    f"- **التصنيف:** {f['category_ar']} ({f['diet_tag']})\n"
                )
            return "\n".join(reply_lines), food_matches

        # 3. Search Exercises / Splits query — strictly separate Home vs Gym
        if knowledge_base.is_home_query(user_text):
            if any(kw in norm_q for kw in ["جدول", "سبليت", "ايام", "split", "ppl", "full body"]):
                days_match = re.search(r"(\d)\s*(?:ايام|أيام|يوم|days)", norm_q)
                req_days = int(days_match.group(1)) if days_match else (session.state.get("training_days") or 4)
                req_days = max(2, min(6, req_days))
                home_splits = knowledge_base.get_home_splits(days_per_week=req_days)
                if home_splits:
                    lines = [f"🏠 **جدول التمارين المنزلية المعتمد ({req_days} أيام — {home_splits[0]['split_type']}):**\n"]
                    for s in home_splits:
                        lines.append(f"🔹 **{s['day_name']}**: {s['exercises']}")
                    return "\n".join(lines), home_splits

            home_matches = knowledge_base.search_home_exercises(query=user_text, limit=4)
            if home_matches:
                reply_lines = ["🏠 **أفضل التمارين المنزلية المقترحة من قاعدة بيانات المنزل (بدون خلط مع الجيم):**\n"]
                for ex in home_matches:
                    reply_lines.append(
                        f"🏡 **{ex.get('name_ar', '')}** ({ex.get('name_en', '')}):\n"
                        f"- **العضلة المستهدفة:** {ex.get('muscle_ar', '')} ({ex.get('primary_muscles', '')})\n"
                        f"- **الأداة:** {ex.get('equipment', '')}\n"
                        f"- 📌 **إرشادات الأداء:** {ex.get('importance_focus', '')}\n"
                    )
                return "\n".join(reply_lines), home_matches

        # 3b. Search Gym Exercises query (e.g. تمرين صدر، تمرين ضهر، باي، سكوات، بنش)
        exercise_matches = knowledge_base.search_exercises(query=user_text, limit=3)
        if exercise_matches and any(
            kw in norm_q
            for kw in [
                "تمرين", "تمارين", "عضلة", "صدر", "ظهر", "ضهر", "كتف", "باي", "تراي",
                "ارجل", "رجل", "سكوات", "بنش", "عقله", "ديدلفت", "بطن"
            ]
        ):
            reply_lines = [f"💪 **أفضل التمارين المقترحة من قاعدة بيانات الجيم المعتمدة:**\n"]
            for ex in exercise_matches:
                reply_lines.append(
                    f"🏋️ **{ex.get('name_ar', '')}** ({ex.get('name_en', '')}):\n"
                    f"- **العضلة المستهدفة:** {ex.get('primary_muscles', '')}\n"
                    f"- **الأداة المستخدمة:** {ex.get('equipment', '')} | **المستوى:** {ex.get('level', '')}\n"
                    f"- 📌 **إرشادات التكنيك والسلامة:** {ex.get('importance_focus', 'اهتم بالتحكم بالأوزان والمدى الحركي الكامل.')}\n"
                )
            return "\n".join(reply_lines), exercise_matches

        # 4. Training Splits query
        if any(kw in norm_q for kw in ["جدول", "سبليت", "split", "ايام تمرين", "ppl", "upper lower", "full body"]):
            splits = knowledge_base.get_training_splits(days_per_week=session.state.get("training_days") or 4)
            if splits:
                split_summary = [f"📋 **جدول التدريب المعتمد (وفق معايير NSCA / ACSM):**\n"]
                for s in splits[:3]:
                    split_summary.append(
                        f"🔹 **{s.get('day_name', '')}** ({s.get('split_type', '')}):\n"
                        f"  - العضلات المستهدفة: {s.get('muscle_groups_targeted', '')}\n"
                        f"  - عدد التمارين: {s.get('exercises_per_day', '')} | المجموعات: {s.get('sets_per_exercise', '')} مجموعات ({s.get('reps_range', '')} تكرار)\n"
                        f"  - فترة الراحة: {s.get('rest_seconds', '60-90')} ثانية\n"
                    )
                return "\n".join(split_summary), splits

        # 5. General Fitness Science Advice
        return (
            "أهلاً بك يا بطل! 🌟 أنا تحت أمرك للإجابة عن كل ما يخص خطتك الرياضية والغذائية.\n\n"
            "يمكنك سؤالي عن:\n"
            "- 🎯 **حساب السعرات بدقة:** اكتب وزنك، طولك، عمرك، ونشاطك لحسابها فوراً.\n"
            "- 🥗 **الأطعمة والبدائل:** اسأل عن أي طعام مصري لمعرفة سعراته وماكروزه أو إيجاد بديل مناسب له.\n"
            "- 🏋️ **التمارين الرياضية:** اسأل عن أي عضلة أو تمرين لمعرفة التكنيك الصحيح وتفادي الإصابات.\n"
            "وضحلي سؤالك بالتفصيل وهساعدك بكل سرور! 💪",
            None,
        )


# Global default chatbot engine
default_chatbot_engine = ChatbotEngine()
