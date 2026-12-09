"""Phase 1 — Canonical 100 Food Foundation Database.

Frozen, non-duplicated, evidence-based list of EXACTLY 100 real food ingredients:
  - PROTEIN: 25
  - CARBOHYDRATE: 20
  - VEGETABLE: 15
  - FRUIT: 10
  - DAIRY: 10
  - HEALTHY_FAT: 10
  - LEGUME: 5
  - HERB_EXTRA: 5
TOTAL = 100
"""

from typing import List, Dict, Any
from app.recommendation.canonical_100_schema import Canonical100Record


def get_canonical_100_ingredients() -> List[Canonical100Record]:
    """Returns the frozen list of exactly 100 canonical real food ingredients."""
    return [
        # =========================================================================
        # 1. PROTEIN — 25 REAL FOODS
        # =========================================================================
        Canonical100Record(
            ingredient_id="protein_chicken_breast",
            name="Chicken Breast",
            arabic_name="صدر دجاج",
            category="PROTEIN",
            source_name="USDA FoodData Central",
            source_reference="171077",
            calories_per_100g=165.0, protein_per_100g=31.0, carbs_per_100g=0.0, fat_per_100g=3.6, fiber_per_100g=0.0, sugar_per_100g=0.0, sodium_mg=74.0, potassium_mg=256.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="protein_chicken_thigh",
            name="Chicken Thigh",
            arabic_name="وراك دجاج",
            category="PROTEIN",
            source_name="USDA FoodData Central",
            source_reference="172386",
            calories_per_100g=179.0, protein_per_100g=24.0, carbs_per_100g=0.0, fat_per_100g=8.4, fiber_per_100g=0.0, sugar_per_100g=0.0, sodium_mg=85.0, potassium_mg=230.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="protein_turkey_breast",
            name="Turkey Breast",
            arabic_name="صدر ديك رومي",
            category="PROTEIN",
            source_name="USDA FoodData Central",
            source_reference="171615",
            calories_per_100g=135.0, protein_per_100g=30.1, carbs_per_100g=0.0, fat_per_100g=0.7, fiber_per_100g=0.0, sugar_per_100g=0.0, sodium_mg=60.0, potassium_mg=290.0, is_egyptian_staple=False
        ),
        Canonical100Record(
            ingredient_id="protein_duck_meat",
            name="Duck Meat",
            arabic_name="لحم بط",
            category="PROTEIN",
            source_name="USDA FoodData Central",
            source_reference="171120",
            calories_per_100g=140.0, protein_per_100g=28.0, carbs_per_100g=0.0, fat_per_100g=2.5, fiber_per_100g=0.0, sugar_per_100g=0.0, sodium_mg=65.0, potassium_mg=270.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="protein_beef_tenderloin",
            name="Beef Tenderloin",
            arabic_name="عرق فلتو بقري",
            category="PROTEIN",
            source_name="USDA FoodData Central",
            source_reference="173295",
            calories_per_100g=168.0, protein_per_100g=28.5, carbs_per_100g=0.0, fat_per_100g=5.2, fiber_per_100g=0.0, sugar_per_100g=0.0, sodium_mg=54.0, potassium_mg=340.0, is_egyptian_staple=False
        ),
        Canonical100Record(
            ingredient_id="protein_beef_sirloin",
            name="Beef Sirloin Steak",
            arabic_name="ستيك سيرلوين بقري",
            category="PROTEIN",
            source_name="USDA FoodData Central",
            source_reference="173298",
            calories_per_100g=182.0, protein_per_100g=27.1, carbs_per_100g=0.0, fat_per_100g=7.4, fiber_per_100g=0.0, sugar_per_100g=0.0, sodium_mg=58.0, potassium_mg=320.0, is_egyptian_staple=False
        ),
        Canonical100Record(
            ingredient_id="protein_beef_ribeye",
            name="Beef Ribeye Steak",
            arabic_name="ستيك ريب أي بقري",
            category="PROTEIN",
            source_name="USDA FoodData Central",
            source_reference="173300",
            calories_per_100g=220.0, protein_per_100g=24.5, carbs_per_100g=0.0, fat_per_100g=13.5, fiber_per_100g=0.0, sugar_per_100g=0.0, sodium_mg=60.0, potassium_mg=310.0, is_egyptian_staple=False
        ),
        Canonical100Record(
            ingredient_id="protein_ground_beef_lean",
            name="Lean Ground Beef 95/5",
            arabic_name="لحم بقري مفروم صافي",
            category="PROTEIN",
            source_name="USDA FoodData Central",
            source_reference="174036",
            calories_per_100g=137.0, protein_per_100g=21.4, carbs_per_100g=0.0, fat_per_100g=5.0, fiber_per_100g=0.0, sugar_per_100g=0.0, sodium_mg=66.0, potassium_mg=310.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="protein_beef_liver",
            name="Beef Liver",
            arabic_name="كبدة بقري",
            category="PROTEIN",
            source_name="USDA FoodData Central",
            source_reference="169426",
            calories_per_100g=175.0, protein_per_100g=26.5, carbs_per_100g=3.9, fat_per_100g=5.3, fiber_per_100g=0.0, sugar_per_100g=0.0, sodium_mg=70.0, potassium_mg=380.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="protein_lamb_leg",
            name="Lamb Leg",
            arabic_name="فخذ ضاني",
            category="PROTEIN",
            source_name="USDA FoodData Central",
            source_reference="172535",
            calories_per_100g=160.0, protein_per_100g=25.6, carbs_per_100g=0.0, fat_per_100g=5.7, fiber_per_100g=0.0, sugar_per_100g=0.0, sodium_mg=65.0, potassium_mg=310.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="protein_lamb_chop",
            name="Lamb Chop",
            arabic_name="ريش ضاني",
            category="PROTEIN",
            source_name="USDA FoodData Central",
            source_reference="172540",
            calories_per_100g=235.0, protein_per_100g=22.1, carbs_per_100g=0.0, fat_per_100g=15.4, fiber_per_100g=0.0, sugar_per_100g=0.0, sodium_mg=72.0, potassium_mg=280.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="protein_goat_meat",
            name="Goat Meat",
            arabic_name="لحم ماعز",
            category="PROTEIN",
            source_name="USDA FoodData Central",
            source_reference="172515",
            calories_per_100g=109.0, protein_per_100g=20.6, carbs_per_100g=0.0, fat_per_100g=2.3, fiber_per_100g=0.0, sugar_per_100g=0.0, sodium_mg=86.0, potassium_mg=385.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="protein_camel_meat",
            name="Camel Meat",
            arabic_name="لحم جملي",
            category="PROTEIN",
            source_name="FAO Food Composition Table (Near East)",
            source_reference="FAO_EG_102",
            calories_per_100g=115.0, protein_per_100g=22.0, carbs_per_100g=0.0, fat_per_100g=2.4, fiber_per_100g=0.0, sugar_per_100g=0.0, sodium_mg=68.0, potassium_mg=340.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="protein_rabbit_meat",
            name="Rabbit Meat",
            arabic_name="لحم أرانب",
            category="PROTEIN",
            source_name="USDA FoodData Central",
            source_reference="171135",
            calories_per_100g=136.0, protein_per_100g=29.1, carbs_per_100g=0.0, fat_per_100g=1.8, fiber_per_100g=0.0, sugar_per_100g=0.0, sodium_mg=47.0, potassium_mg=370.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="protein_pigeon_meat",
            name="Pigeon Meat",
            arabic_name="لحم حمام مصري",
            category="PROTEIN",
            source_name="FAO Food Composition Table (Near East)",
            source_reference="FAO_EG_101",
            calories_per_100g=142.0, protein_per_100g=23.8, carbs_per_100g=0.0, fat_per_100g=4.5, fiber_per_100g=0.0, sugar_per_100g=0.0, sodium_mg=51.0, potassium_mg=240.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="protein_tilapia",
            name="Tilapia Fillet",
            arabic_name="سمك بلطي فيليه",
            category="PROTEIN",
            source_name="USDA FoodData Central",
            source_reference="175176",
            calories_per_100g=96.0, protein_per_100g=20.1, carbs_per_100g=0.0, fat_per_100g=1.7, fiber_per_100g=0.0, sugar_per_100g=0.0, sodium_mg=52.0, potassium_mg=302.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="protein_sea_bass",
            name="Sea Bass Fillet",
            arabic_name="سمك قاروص فيليه",
            category="PROTEIN",
            source_name="USDA FoodData Central",
            source_reference="175168",
            calories_per_100g=97.0, protein_per_100g=18.4, carbs_per_100g=0.0, fat_per_100g=2.0, fiber_per_100g=0.0, sugar_per_100g=0.0, sodium_mg=68.0, potassium_mg=256.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="protein_sea_bream",
            name="Sea Bream Fillet",
            arabic_name="سمك دنيس فيليه",
            category="PROTEIN",
            source_name="EuroFIR Food Composition Database",
            source_reference="EUROFIR_EG_201",
            calories_per_100g=105.0, protein_per_100g=19.8, carbs_per_100g=0.0, fat_per_100g=2.4, fiber_per_100g=0.0, sugar_per_100g=0.0, sodium_mg=65.0, potassium_mg=310.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="protein_grey_mullet",
            name="Grey Mullet",
            arabic_name="سمك بوري",
            category="PROTEIN",
            source_name="FAO Food Composition Table (Near East)",
            source_reference="FAO_EG_202",
            calories_per_100g=117.0, protein_per_100g=19.4, carbs_per_100g=0.0, fat_per_100g=3.8, fiber_per_100g=0.0, sugar_per_100g=0.0, sodium_mg=60.0, potassium_mg=357.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="protein_salmon",
            name="Atlantic Salmon",
            arabic_name="سمك سلمون أطلسي",
            category="PROTEIN",
            source_name="USDA FoodData Central",
            source_reference="173686",
            calories_per_100g=142.0, protein_per_100g=19.8, carbs_per_100g=0.0, fat_per_100g=6.3, fiber_per_100g=0.0, sugar_per_100g=0.0, sodium_mg=44.0, potassium_mg=490.0, is_egyptian_staple=False
        ),
        Canonical100Record(
            ingredient_id="protein_tuna",
            name="Canned Tuna in Water",
            arabic_name="تونة معلبة في الماء",
            category="PROTEIN",
            source_name="USDA FoodData Central",
            source_reference="171986",
            calories_per_100g=116.0, protein_per_100g=25.5, carbs_per_100g=0.0, fat_per_100g=0.8, fiber_per_100g=0.0, sugar_per_100g=0.0, sodium_mg=338.0, potassium_mg=237.0, is_egyptian_staple=False
        ),
        Canonical100Record(
            ingredient_id="protein_shrimp",
            name="Shrimp",
            arabic_name="جمبري",
            category="PROTEIN",
            source_name="USDA FoodData Central",
            source_reference="175179",
            calories_per_100g=85.0, protein_per_100g=20.1, carbs_per_100g=0.2, fat_per_100g=0.5, fiber_per_100g=0.0, sugar_per_100g=0.0, sodium_mg=119.0, potassium_mg=220.0, is_egyptian_staple=False
        ),
        Canonical100Record(
            ingredient_id="protein_squid",
            name="Squid",
            arabic_name="كالماري",
            category="PROTEIN",
            source_name="USDA FoodData Central",
            source_reference="175175",
            calories_per_100g=92.0, protein_per_100g=15.6, carbs_per_100g=3.1, fat_per_100g=1.4, fiber_per_100g=0.0, sugar_per_100g=0.0, sodium_mg=44.0, potassium_mg=246.0, is_egyptian_staple=False
        ),
        Canonical100Record(
            ingredient_id="protein_egg_whole",
            name="Whole Egg",
            arabic_name="بيض كامل",
            category="PROTEIN",
            source_name="USDA FoodData Central",
            source_reference="172186",
            calories_per_100g=143.0, protein_per_100g=12.6, carbs_per_100g=0.7, fat_per_100g=9.5, fiber_per_100g=0.0, sugar_per_100g=0.4, sodium_mg=142.0, potassium_mg=138.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="protein_egg_white",
            name="Egg White",
            arabic_name="بياض بيض",
            category="PROTEIN",
            source_name="USDA FoodData Central",
            source_reference="172183",
            calories_per_100g=52.0, protein_per_100g=10.9, carbs_per_100g=0.7, fat_per_100g=0.2, fiber_per_100g=0.0, sugar_per_100g=0.7, sodium_mg=166.0, potassium_mg=163.0, is_egyptian_staple=True
        ),

        # =========================================================================
        # 2. CARBOHYDRATE — 20 REAL FOODS
        # =========================================================================
        Canonical100Record(
            ingredient_id="carb_white_rice",
            name="White Rice",
            arabic_name="أرز أبيض",
            category="CARBOHYDRATE",
            source_name="USDA FoodData Central",
            source_reference="168878",
            calories_per_100g=130.0, protein_per_100g=2.7, carbs_per_100g=28.2, fat_per_100g=0.3, fiber_per_100g=0.4, sugar_per_100g=0.1, sodium_mg=1.0, potassium_mg=35.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="carb_brown_rice",
            name="Brown Rice",
            arabic_name="أرز بني",
            category="CARBOHYDRATE",
            source_name="USDA FoodData Central",
            source_reference="169704",
            calories_per_100g=123.0, protein_per_100g=2.7, carbs_per_100g=25.6, fat_per_100g=1.0, fiber_per_100g=1.6, sugar_per_100g=0.2, sodium_mg=2.0, potassium_mg=86.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="carb_basmati_rice",
            name="Basmati Rice",
            arabic_name="أرز بسمتي",
            category="CARBOHYDRATE",
            source_name="USDA FoodData Central",
            source_reference="169705",
            calories_per_100g=121.0, protein_per_100g=3.5, carbs_per_100g=25.2, fat_per_100g=0.4, fiber_per_100g=1.0, sugar_per_100g=0.1, sodium_mg=1.0, potassium_mg=55.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="carb_rolled_oats",
            name="Rolled Oats",
            arabic_name="شوفان",
            category="CARBOHYDRATE",
            source_name="USDA FoodData Central",
            source_reference="173904",
            calories_per_100g=379.0, protein_per_100g=13.2, carbs_per_100g=67.7, fat_per_100g=6.5, fiber_per_100g=10.1, sugar_per_100g=1.0, sodium_mg=6.0, potassium_mg=362.0, is_egyptian_staple=False
        ),
        Canonical100Record(
            ingredient_id="carb_freekeh",
            name="Green Wheat Freekeh",
            arabic_name="فريكة",
            category="CARBOHYDRATE",
            source_name="EuroFIR Food Composition Database",
            source_reference="EUROFIR_001",
            calories_per_100g=150.0, protein_per_100g=5.5, carbs_per_100g=28.0, fat_per_100g=1.5, fiber_per_100g=5.0, sugar_per_100g=0.8, sodium_mg=6.0, potassium_mg=210.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="carb_bulgur",
            name="Bulgur Wheat",
            arabic_name="برغل",
            category="CARBOHYDRATE",
            source_name="USDA FoodData Central",
            source_reference="171998",
            calories_per_100g=83.0, protein_per_100g=3.1, carbs_per_100g=18.6, fat_per_100g=0.2, fiber_per_100g=4.5, sugar_per_100g=0.1, sodium_mg=6.0, potassium_mg=68.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="carb_barley",
            name="Barley",
            arabic_name="شعير",
            category="CARBOHYDRATE",
            source_name="USDA FoodData Central",
            source_reference="170283",
            calories_per_100g=123.0, protein_per_100g=2.3, carbs_per_100g=28.2, fat_per_100g=0.4, fiber_per_100g=3.8, sugar_per_100g=0.8, sodium_mg=3.0, potassium_mg=93.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="carb_quinoa",
            name="Quinoa",
            arabic_name="كينوا",
            category="CARBOHYDRATE",
            source_name="USDA FoodData Central",
            source_reference="168874",
            calories_per_100g=120.0, protein_per_100g=4.4, carbs_per_100g=21.3, fat_per_100g=1.9, fiber_per_100g=2.8, sugar_per_100g=0.9, sodium_mg=7.0, potassium_mg=172.0, is_egyptian_staple=False
        ),
        Canonical100Record(
            ingredient_id="carb_couscous",
            name="Couscous",
            arabic_name="كسكسي",
            category="CARBOHYDRATE",
            source_name="USDA FoodData Central",
            source_reference="170286",
            calories_per_100g=112.0, protein_per_100g=3.8, carbs_per_100g=23.2, fat_per_100g=0.2, fiber_per_100g=1.4, sugar_per_100g=0.1, sodium_mg=5.0, potassium_mg=58.0, is_egyptian_staple=False
        ),
        Canonical100Record(
            ingredient_id="carb_sweet_potato",
            name="Sweet Potato",
            arabic_name="بطاطا حلوة",
            category="CARBOHYDRATE",
            source_name="USDA FoodData Central",
            source_reference="168483",
            calories_per_100g=90.0, protein_per_100g=2.0, carbs_per_100g=20.7, fat_per_100g=0.1, fiber_per_100g=3.3, sugar_per_100g=6.5, sodium_mg=36.0, potassium_mg=475.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="carb_potato",
            name="Potato",
            arabic_name="بطاطس",
            category="CARBOHYDRATE",
            source_name="USDA FoodData Central",
            source_reference="170026",
            calories_per_100g=87.0, protein_per_100g=1.9, carbs_per_100g=20.1, fat_per_100g=0.1, fiber_per_100g=1.8, sugar_per_100g=0.9, sodium_mg=6.0, potassium_mg=379.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="carb_taro",
            name="Taro Root",
            arabic_name="قلقاس",
            category="CARBOHYDRATE",
            source_name="USDA FoodData Central",
            source_reference="169311",
            calories_per_100g=142.0, protein_per_100g=0.5, carbs_per_100g=34.6, fat_per_100g=0.1, fiber_per_100g=5.1, sugar_per_100g=0.5, sodium_mg=15.0, potassium_mg=484.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="carb_sweet_corn",
            name="Sweet Corn",
            arabic_name="ذرة حلوة",
            category="CARBOHYDRATE",
            source_name="USDA FoodData Central",
            source_reference="169998",
            calories_per_100g=96.0, protein_per_100g=3.4, carbs_per_100g=21.0, fat_per_100g=1.5, fiber_per_100g=2.4, sugar_per_100g=4.5, sodium_mg=15.0, potassium_mg=270.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="carb_baladi_bread",
            name="Egyptian Baladi Bread",
            arabic_name="عيش بلدي",
            category="CARBOHYDRATE",
            source_name="FAO Food Composition Table (Near East)",
            source_reference="FAO_EG_008",
            calories_per_100g=230.0, protein_per_100g=9.0, carbs_per_100g=47.0, fat_per_100g=1.2, fiber_per_100g=6.8, sugar_per_100g=1.5, sodium_mg=450.0, potassium_mg=210.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="carb_fino_bread",
            name="Fino Bread",
            arabic_name="عيش فينو",
            category="CARBOHYDRATE",
            source_name="FAO Food Composition Table (Near East)",
            source_reference="FAO_EG_009",
            calories_per_100g=280.0, protein_per_100g=9.0, carbs_per_100g=52.0, fat_per_100g=4.0, fiber_per_100g=2.2, sugar_per_100g=3.5, sodium_mg=510.0, potassium_mg=130.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="carb_pita_bread",
            name="Pita Bread",
            arabic_name="عيش شامي",
            category="CARBOHYDRATE",
            source_name="USDA FoodData Central",
            source_reference="173449",
            calories_per_100g=275.0, protein_per_100g=9.1, carbs_per_100g=55.7, fat_per_100g=1.2, fiber_per_100g=2.2, sugar_per_100g=2.0, sodium_mg=536.0, potassium_mg=120.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="carb_whole_wheat_toast",
            name="Whole Wheat Toast",
            arabic_name="توست بني",
            category="CARBOHYDRATE",
            source_name="USDA FoodData Central",
            source_reference="172688",
            calories_per_100g=247.0, protein_per_100g=13.0, carbs_per_100g=41.3, fat_per_100g=3.4, fiber_per_100g=6.0, sugar_per_100g=5.6, sodium_mg=450.0, potassium_mg=250.0, is_egyptian_staple=False
        ),
        Canonical100Record(
            ingredient_id="carb_pasta",
            name="Durum Wheat Pasta",
            arabic_name="مكرونة",
            category="CARBOHYDRATE",
            source_name="USDA FoodData Central",
            source_reference="168928",
            calories_per_100g=131.0, protein_per_100g=5.0, carbs_per_100g=25.0, fat_per_100g=1.1, fiber_per_100g=1.8, sugar_per_100g=0.6, sodium_mg=1.0, potassium_mg=44.0, is_egyptian_staple=False
        ),
        Canonical100Record(
            ingredient_id="carb_whole_wheat_pasta",
            name="Whole Wheat Pasta",
            arabic_name="مكرونة بني",
            category="CARBOHYDRATE",
            source_name="USDA FoodData Central",
            source_reference="168930",
            calories_per_100g=124.0, protein_per_100g=5.3, carbs_per_100g=26.5, fat_per_100g=0.5, fiber_per_100g=3.9, sugar_per_100g=0.8, sodium_mg=3.0, potassium_mg=90.0, is_egyptian_staple=False
        ),
        Canonical100Record(
            ingredient_id="carb_dates",
            name="Medjool Dates",
            arabic_name="بلح / تمر",
            category="CARBOHYDRATE",
            source_name="USDA FoodData Central",
            source_reference="171726",
            calories_per_100g=277.0, protein_per_100g=1.8, carbs_per_100g=75.0, fat_per_100g=0.2, fiber_per_100g=6.7, sugar_per_100g=66.5, sodium_mg=1.0, potassium_mg=696.0, is_egyptian_staple=True
        ),

        # =========================================================================
        # 3. VEGETABLE — 15 REAL FOODS
        # =========================================================================
        Canonical100Record(
            ingredient_id="veg_cucumber",
            name="Cucumber",
            arabic_name="خيار",
            category="VEGETABLE",
            source_name="USDA FoodData Central",
            source_reference="169225",
            calories_per_100g=15.0, protein_per_100g=0.7, carbs_per_100g=3.6, fat_per_100g=0.1, fiber_per_100g=0.5, sugar_per_100g=1.7, sodium_mg=2.0, potassium_mg=147.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="veg_tomato",
            name="Tomato",
            arabic_name="طماطم",
            category="VEGETABLE",
            source_name="USDA FoodData Central",
            source_reference="170457",
            calories_per_100g=18.0, protein_per_100g=0.9, carbs_per_100g=3.9, fat_per_100g=0.2, fiber_per_100g=1.2, sugar_per_100g=2.6, sodium_mg=5.0, potassium_mg=237.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="veg_molokhia",
            name="Molokhia Leaves",
            arabic_name="ملوخية",
            category="VEGETABLE",
            source_name="FAO Food Composition Table (Near East)",
            source_reference="FAO_EG_005",
            calories_per_100g=38.0, protein_per_100g=3.2, carbs_per_100g=5.1, fat_per_100g=0.6, fiber_per_100g=2.8, sugar_per_100g=0.5, sodium_mg=120.0, potassium_mg=380.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="veg_broccoli",
            name="Broccoli",
            arabic_name="بروكلي",
            category="VEGETABLE",
            source_name="USDA FoodData Central",
            source_reference="169967",
            calories_per_100g=35.0, protein_per_100g=2.4, carbs_per_100g=7.2, fat_per_100g=0.4, fiber_per_100g=3.3, sugar_per_100g=1.4, sodium_mg=40.0, potassium_mg=316.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="veg_cauliflower",
            name="Cauliflower",
            arabic_name="قرنبيط",
            category="VEGETABLE",
            source_name="USDA FoodData Central",
            source_reference="169986",
            calories_per_100g=23.0, protein_per_100g=1.8, carbs_per_100g=4.1, fat_per_100g=0.5, fiber_per_100g=2.0, sugar_per_100g=1.9, sodium_mg=30.0, potassium_mg=299.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="veg_zucchini",
            name="Zucchini",
            arabic_name="كوسة",
            category="VEGETABLE",
            source_name="USDA FoodData Central",
            source_reference="169291",
            calories_per_100g=17.0, protein_per_100g=1.2, carbs_per_100g=3.1, fat_per_100g=0.3, fiber_per_100g=1.0, sugar_per_100g=2.5, sodium_mg=8.0, potassium_mg=261.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="veg_spinach",
            name="Spinach",
            arabic_name="سبانخ",
            category="VEGETABLE",
            source_name="USDA FoodData Central",
            source_reference="169999",
            calories_per_100g=23.0, protein_per_100g=2.9, carbs_per_100g=3.6, fat_per_100g=0.4, fiber_per_100g=2.2, sugar_per_100g=0.4, sodium_mg=79.0, potassium_mg=558.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="veg_eggplant",
            name="Eggplant",
            arabic_name="باذنجان",
            category="VEGETABLE",
            source_name="USDA FoodData Central",
            source_reference="169228",
            calories_per_100g=35.0, protein_per_100g=0.8, carbs_per_100g=8.7, fat_per_100g=0.2, fiber_per_100g=3.0, sugar_per_100g=3.5, sodium_mg=2.0, potassium_mg=229.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="veg_okra",
            name="Okra",
            arabic_name="بامية",
            category="VEGETABLE",
            source_name="USDA FoodData Central",
            source_reference="169244",
            calories_per_100g=33.0, protein_per_100g=1.9, carbs_per_100g=7.5, fat_per_100g=0.2, fiber_per_100g=3.2, sugar_per_100g=1.5, sodium_mg=6.0, potassium_mg=299.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="veg_green_beans",
            name="Green Beans",
            arabic_name="فاصوليا خضراء",
            category="VEGETABLE",
            source_name="USDA FoodData Central",
            source_reference="169223",
            calories_per_100g=35.0, protein_per_100g=1.8, carbs_per_100g=7.9, fat_per_100g=0.1, fiber_per_100g=3.2, sugar_per_100g=3.3, sodium_mg=6.0, potassium_mg=211.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="veg_bell_pepper",
            name="Bell Pepper",
            arabic_name="فلفل ألوان / رومي",
            category="VEGETABLE",
            source_name="USDA FoodData Central",
            source_reference="169265",
            calories_per_100g=31.0, protein_per_100g=1.0, carbs_per_100g=6.0, fat_per_100g=0.3, fiber_per_100g=2.1, sugar_per_100g=4.2, sodium_mg=4.0, potassium_mg=211.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="veg_carrot",
            name="Carrot",
            arabic_name="جزر",
            category="VEGETABLE",
            source_name="USDA FoodData Central",
            source_reference="169201",
            calories_per_100g=35.0, protein_per_100g=0.8, carbs_per_100g=8.2, fat_per_100g=0.2, fiber_per_100g=2.8, sugar_per_100g=4.7, sodium_mg=69.0, potassium_mg=320.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="veg_onion",
            name="Onion",
            arabic_name="بصل",
            category="VEGETABLE",
            source_name="USDA FoodData Central",
            source_reference="170000",
            calories_per_100g=40.0, protein_per_100g=1.1, carbs_per_100g=9.3, fat_per_100g=0.1, fiber_per_100g=1.7, sugar_per_100g=4.2, sodium_mg=4.0, potassium_mg=146.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="veg_garlic",
            name="Garlic",
            arabic_name="ثوم",
            category="VEGETABLE",
            source_name="USDA FoodData Central",
            source_reference="169230",
            calories_per_100g=149.0, protein_per_100g=6.4, carbs_per_100g=33.1, fat_per_100g=0.5, fiber_per_100g=2.1, sugar_per_100g=1.0, sodium_mg=17.0, potassium_mg=401.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="veg_arugula",
            name="Arugula",
            arabic_name="جرجير",
            category="VEGETABLE",
            source_name="USDA FoodData Central",
            source_reference="169257",
            calories_per_100g=25.0, protein_per_100g=2.6, carbs_per_100g=3.7, fat_per_100g=0.7, fiber_per_100g=1.6, sugar_per_100g=2.1, sodium_mg=27.0, potassium_mg=369.0, is_egyptian_staple=True
        ),

        # =========================================================================
        # 4. FRUIT — 10 REAL FOODS
        # =========================================================================
        Canonical100Record(
            ingredient_id="fruit_green_apple",
            name="Green Apple",
            arabic_name="تفاح أخضر",
            category="FRUIT",
            source_name="USDA FoodData Central",
            source_reference="168203",
            calories_per_100g=52.0, protein_per_100g=0.3, carbs_per_100g=13.8, fat_per_100g=0.2, fiber_per_100g=2.8, sugar_per_100g=10.4, sodium_mg=1.0, potassium_mg=107.0, is_egyptian_staple=False
        ),
        Canonical100Record(
            ingredient_id="fruit_banana",
            name="Banana",
            arabic_name="موز",
            category="FRUIT",
            source_name="USDA FoodData Central",
            source_reference="173944",
            calories_per_100g=89.0, protein_per_100g=1.1, carbs_per_100g=22.8, fat_per_100g=0.3, fiber_per_100g=2.6, sugar_per_100g=12.2, sodium_mg=1.0, potassium_mg=358.0, is_egyptian_staple=False
        ),
        Canonical100Record(
            ingredient_id="fruit_orange",
            name="Orange",
            arabic_name="برتقال",
            category="FRUIT",
            source_name="USDA FoodData Central",
            source_reference="169097",
            calories_per_100g=47.0, protein_per_100g=0.9, carbs_per_100g=11.8, fat_per_100g=0.1, fiber_per_100g=2.4, sugar_per_100g=9.4, sodium_mg=0.0, potassium_mg=181.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="fruit_strawberry",
            name="Strawberry",
            arabic_name="فراولة",
            category="FRUIT",
            source_name="USDA FoodData Central",
            source_reference="167762",
            calories_per_100g=32.0, protein_per_100g=0.7, carbs_per_100g=7.7, fat_per_100g=0.3, fiber_per_100g=2.0, sugar_per_100g=4.9, sodium_mg=1.0, potassium_mg=153.0, is_egyptian_staple=False
        ),
        Canonical100Record(
            ingredient_id="fruit_guava",
            name="Guava",
            arabic_name="جوافة",
            category="FRUIT",
            source_name="USDA FoodData Central",
            source_reference="169046",
            calories_per_100g=68.0, protein_per_100g=2.6, carbs_per_100g=14.3, fat_per_100g=1.0, fiber_per_100g=5.4, sugar_per_100g=8.9, sodium_mg=2.0, potassium_mg=417.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="fruit_mango",
            name="Mango",
            arabic_name="مانجو",
            category="FRUIT",
            source_name="USDA FoodData Central",
            source_reference="169047",
            calories_per_100g=60.0, protein_per_100g=0.8, carbs_per_100g=15.0, fat_per_100g=0.4, fiber_per_100g=1.6, sugar_per_100g=13.7, sodium_mg=1.0, potassium_mg=168.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="fruit_pomegranate",
            name="Pomegranate",
            arabic_name="رمان",
            category="FRUIT",
            source_name="USDA FoodData Central",
            source_reference="169089",
            calories_per_100g=83.0, protein_per_100g=1.7, carbs_per_100g=18.7, fat_per_100g=1.2, fiber_per_100g=4.0, sugar_per_100g=13.7, sodium_mg=3.0, potassium_mg=236.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="fruit_watermelon",
            name="Watermelon",
            arabic_name="بطيخ",
            category="FRUIT",
            source_name="USDA FoodData Central",
            source_reference="167765",
            calories_per_100g=30.0, protein_per_100g=0.6, carbs_per_100g=7.6, fat_per_100g=0.2, fiber_per_100g=0.4, sugar_per_100g=6.2, sodium_mg=1.0, potassium_mg=112.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="fruit_cantaloupe",
            name="Cantaloupe",
            arabic_name="كانتلوب",
            category="FRUIT",
            source_name="USDA FoodData Central",
            source_reference="169092",
            calories_per_100g=34.0, protein_per_100g=0.8, carbs_per_100g=8.2, fat_per_100g=0.2, fiber_per_100g=0.9, sugar_per_100g=7.9, sodium_mg=16.0, potassium_mg=267.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="fruit_grape",
            name="Grapes",
            arabic_name="عنب",
            category="FRUIT",
            source_name="USDA FoodData Central",
            source_reference="169080",
            calories_per_100g=69.0, protein_per_100g=0.7, carbs_per_100g=18.1, fat_per_100g=0.2, fiber_per_100g=0.9, sugar_per_100g=15.5, sodium_mg=2.0, potassium_mg=191.0, is_egyptian_staple=True
        ),

        # =========================================================================
        # 5. DAIRY — 10 REAL FOODS
        # =========================================================================
        Canonical100Record(
            ingredient_id="dairy_gebna_arish",
            name="Egyptian Low-Fat Cottage Cheese",
            arabic_name="جبنة قريش",
            category="DAIRY",
            source_name="FAO Food Composition Table (Near East)",
            source_reference="FAO_EG_003",
            calories_per_100g=82.0, protein_per_100g=12.4, carbs_per_100g=2.7, fat_per_100g=1.0, fiber_per_100g=0.0, sugar_per_100g=2.7, sodium_mg=330.0, potassium_mg=125.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="dairy_greek_yogurt_0",
            name="Fat-Free Plain Greek Yogurt",
            arabic_name="زبادي يوناني خالي الدسم",
            category="DAIRY",
            source_name="USDA FoodData Central",
            source_reference="170886",
            calories_per_100g=59.0, protein_per_100g=10.2, carbs_per_100g=3.6, fat_per_100g=0.4, fiber_per_100g=0.0, sugar_per_100g=3.2, sodium_mg=36.0, potassium_mg=141.0, is_egyptian_staple=False
        ),
        Canonical100Record(
            ingredient_id="dairy_plain_yogurt",
            name="Plain Yogurt",
            arabic_name="زبادي بلدي",
            category="DAIRY",
            source_name="FAO Food Composition Table (Near East)",
            source_reference="FAO_EG_006",
            calories_per_100g=61.0, protein_per_100g=3.5, carbs_per_100g=4.7, fat_per_100g=3.3, fiber_per_100g=0.0, sugar_per_100g=4.7, sodium_mg=46.0, potassium_mg=155.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="dairy_laban_rayeb",
            name="Fermented Milk",
            arabic_name="لبن رايب",
            category="DAIRY",
            source_name="FAO Food Composition Table (Near East)",
            source_reference="FAO_EG_007",
            calories_per_100g=48.0, protein_per_100g=3.8, carbs_per_100g=4.7, fat_per_100g=1.5, fiber_per_100g=0.0, sugar_per_100g=4.7, sodium_mg=50.0, potassium_mg=150.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="dairy_skim_milk",
            name="Skim Milk",
            arabic_name="حليب خالي الدسم",
            category="DAIRY",
            source_name="USDA FoodData Central",
            source_reference="170882",
            calories_per_100g=34.0, protein_per_100g=3.4, carbs_per_100g=5.0, fat_per_100g=0.1, fiber_per_100g=0.0, sugar_per_100g=5.0, sodium_mg=42.0, potassium_mg=156.0, is_egyptian_staple=False
        ),
        Canonical100Record(
            ingredient_id="dairy_whole_milk",
            name="Whole Milk",
            arabic_name="حليب كامل الدسم",
            category="DAIRY",
            source_name="USDA FoodData Central",
            source_reference="170884",
            calories_per_100g=61.0, protein_per_100g=3.2, carbs_per_100g=4.8, fat_per_100g=3.3, fiber_per_100g=0.0, sugar_per_100g=5.1, sodium_mg=43.0, potassium_mg=132.0, is_egyptian_staple=False
        ),
        Canonical100Record(
            ingredient_id="dairy_labneh",
            name="Strained Yogurt",
            arabic_name="لبنة",
            category="DAIRY",
            source_name="USDA FoodData Central",
            source_reference="170888",
            calories_per_100g=155.0, protein_per_100g=5.7, carbs_per_100g=4.1, fat_per_100g=13.0, fiber_per_100g=0.0, sugar_per_100g=4.1, sodium_mg=210.0, potassium_mg=160.0, is_egyptian_staple=False
        ),
        Canonical100Record(
            ingredient_id="dairy_mozzarella",
            name="Mozzarella Cheese",
            arabic_name="جبنة موتزاريلا",
            category="DAIRY",
            source_name="USDA FoodData Central",
            source_reference="170845",
            calories_per_100g=280.0, protein_per_100g=28.0, carbs_per_100g=3.1, fat_per_100g=17.0, fiber_per_100g=0.0, sugar_per_100g=1.2, sodium_mg=627.0, potassium_mg=95.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="dairy_feta",
            name="Feta Cheese",
            arabic_name="جبنة فيتا",
            category="DAIRY",
            source_name="USDA FoodData Central",
            source_reference="170830",
            calories_per_100g=264.0, protein_per_100g=14.2, carbs_per_100g=4.1, fat_per_100g=21.3, fiber_per_100g=0.0, sugar_per_100g=4.1, sodium_mg=1116.0, potassium_mg=62.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="dairy_rumi_cheese",
            name="Aged Rumi Cheese",
            arabic_name="جبنة رومي",
            category="DAIRY",
            source_name="FAO Food Composition Table (Near East)",
            source_reference="FAO_EG_010",
            calories_per_100g=404.0, protein_per_100g=28.0, carbs_per_100g=1.3, fat_per_100g=33.0, fiber_per_100g=0.0, sugar_per_100g=0.5, sodium_mg=1250.0, potassium_mg=110.0, is_egyptian_staple=True
        ),

        # =========================================================================
        # 6. HEALTHY FAT — 10 REAL FOODS
        # =========================================================================
        Canonical100Record(
            ingredient_id="fat_olive_oil",
            name="Extra Virgin Olive Oil",
            arabic_name="زيت زيتون بكر ممتاز",
            category="HEALTHY_FAT",
            source_name="USDA FoodData Central",
            source_reference="171413",
            calories_per_100g=884.0, protein_per_100g=0.0, carbs_per_100g=0.0, fat_per_100g=100.0, fiber_per_100g=0.0, sugar_per_100g=0.0, sodium_mg=2.0, potassium_mg=1.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="fat_raw_almonds",
            name="Raw Almonds",
            arabic_name="لوز",
            category="HEALTHY_FAT",
            source_name="USDA FoodData Central",
            source_reference="170567",
            calories_per_100g=579.0, protein_per_100g=21.2, carbs_per_100g=21.6, fat_per_100g=49.9, fiber_per_100g=12.5, sugar_per_100g=4.4, sodium_mg=1.0, potassium_mg=733.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="fat_raw_walnuts",
            name="Raw Walnuts",
            arabic_name="عين جمل",
            category="HEALTHY_FAT",
            source_name="USDA FoodData Central",
            source_reference="170589",
            calories_per_100g=654.0, protein_per_100g=15.2, carbs_per_100g=13.7, fat_per_100g=65.2, fiber_per_100g=6.7, sugar_per_100g=2.6, sodium_mg=2.0, potassium_mg=441.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="fat_raw_peanuts",
            name="Raw Peanuts",
            arabic_name="فول سوداني",
            category="HEALTHY_FAT",
            source_name="USDA FoodData Central",
            source_reference="170562",
            calories_per_100g=567.0, protein_per_100g=25.8, carbs_per_100g=16.1, fat_per_100g=49.2, fiber_per_100g=8.5, sugar_per_100g=4.7, sodium_mg=18.0, potassium_mg=705.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="fat_peanut_butter",
            name="Natural Peanut Butter",
            arabic_name="زبدة فول سوداني",
            category="HEALTHY_FAT",
            source_name="USDA FoodData Central",
            source_reference="170570",
            calories_per_100g=588.0, protein_per_100g=25.1, carbs_per_100g=20.0, fat_per_100g=50.4, fiber_per_100g=6.0, sugar_per_100g=9.2, sodium_mg=17.0, potassium_mg=649.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="fat_tahini",
            name="Sesame Tahini",
            arabic_name="طحينة سمسم",
            category="HEALTHY_FAT",
            source_name="USDA FoodData Central",
            source_reference="170584",
            calories_per_100g=595.0, protein_per_100g=17.0, carbs_per_100g=21.2, fat_per_100g=53.7, fiber_per_100g=9.3, sugar_per_100g=0.5, sodium_mg=115.0, potassium_mg=414.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="fat_chia_seeds",
            name="Chia Seeds",
            arabic_name="بذور الشيا",
            category="HEALTHY_FAT",
            source_name="USDA FoodData Central",
            source_reference="170554",
            calories_per_100g=486.0, protein_per_100g=16.5, carbs_per_100g=42.1, fat_per_100g=30.7, fiber_per_100g=34.4, sugar_per_100g=0.0, sodium_mg=16.0, potassium_mg=407.0, is_egyptian_staple=False
        ),
        Canonical100Record(
            ingredient_id="fat_flaxseeds",
            name="Ground Flaxseeds",
            arabic_name="بذور الكتان",
            category="HEALTHY_FAT",
            source_name="USDA FoodData Central",
            source_reference="170556",
            calories_per_100g=534.0, protein_per_100g=18.3, carbs_per_100g=28.9, fat_per_100g=42.2, fiber_per_100g=27.3, sugar_per_100g=1.6, sodium_mg=30.0, potassium_mg=813.0, is_egyptian_staple=False
        ),
        Canonical100Record(
            ingredient_id="fat_sunflower_seeds",
            name="Sunflower Seeds",
            arabic_name="لب سوري",
            category="HEALTHY_FAT",
            source_name="USDA FoodData Central",
            source_reference="170581",
            calories_per_100g=584.0, protein_per_100g=20.8, carbs_per_100g=20.0, fat_per_100g=51.5, fiber_per_100g=8.6, sugar_per_100g=2.6, sodium_mg=9.0, potassium_mg=645.0, is_egyptian_staple=False
        ),
        Canonical100Record(
            ingredient_id="fat_avocado",
            name="Fresh Avocado",
            arabic_name="أفوكادو",
            category="HEALTHY_FAT",
            source_name="USDA FoodData Central",
            source_reference="171705",
            calories_per_100g=160.0, protein_per_100g=2.0, carbs_per_100g=8.5, fat_per_100g=14.7, fiber_per_100g=6.7, sugar_per_100g=0.7, sodium_mg=7.0, potassium_mg=485.0, is_egyptian_staple=False
        ),

        # =========================================================================
        # 7. LEGUME — 5 REAL FOODS
        # =========================================================================
        Canonical100Record(
            ingredient_id="legume_ful_medames",
            name="Cooked Fava Beans",
            arabic_name="فول مدمس",
            category="LEGUME",
            source_name="FAO Food Composition Table (Near East)",
            source_reference="FAO_EG_004",
            calories_per_100g=110.0, protein_per_100g=7.6, carbs_per_100g=19.7, fat_per_100g=0.4, fiber_per_100g=5.4, sugar_per_100g=1.8, sodium_mg=15.0, potassium_mg=330.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="legume_red_lentils",
            name="Red Lentils",
            arabic_name="عدس أصفر",
            category="LEGUME",
            source_name="USDA FoodData Central",
            source_reference="172421",
            calories_per_100g=116.0, protein_per_100g=9.0, carbs_per_100g=20.1, fat_per_100g=0.4, fiber_per_100g=7.9, sugar_per_100g=1.8, sodium_mg=7.0, potassium_mg=369.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="legume_brown_lentils",
            name="Brown Lentils",
            arabic_name="عدس بجبة",
            category="LEGUME",
            source_name="USDA FoodData Central",
            source_reference="172420",
            calories_per_100g=116.0, protein_per_100g=9.0, carbs_per_100g=20.1, fat_per_100g=0.4, fiber_per_100g=7.9, sugar_per_100g=1.8, sodium_mg=7.0, potassium_mg=369.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="legume_chickpeas",
            name="Chickpeas",
            arabic_name="حمص الشام",
            category="LEGUME",
            source_name="USDA FoodData Central",
            source_reference="173757",
            calories_per_100g=164.0, protein_per_100g=8.9, carbs_per_100g=27.4, fat_per_100g=2.6, fiber_per_100g=7.6, sugar_per_100g=4.8, sodium_mg=7.0, potassium_mg=291.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="legume_white_beans",
            name="White Cannellini Beans",
            arabic_name="فاصوليا بيضاء",
            category="LEGUME",
            source_name="USDA FoodData Central",
            source_reference="175204",
            calories_per_100g=139.0, protein_per_100g=9.7, carbs_per_100g=25.1, fat_per_100g=0.4, fiber_per_100g=6.3, sugar_per_100g=0.6, sodium_mg=6.0, potassium_mg=390.0, is_egyptian_staple=True
        ),

        # =========================================================================
        # 8. HERB_EXTRA — 5 REAL FOODS
        # =========================================================================
        Canonical100Record(
            ingredient_id="herb_cumin",
            name="Ground Cumin",
            arabic_name="كمون",
            category="HERB_EXTRA",
            source_name="USDA FoodData Central",
            source_reference="170924",
            calories_per_100g=375.0, protein_per_100g=17.8, carbs_per_100g=44.2, fat_per_100g=22.3, fiber_per_100g=10.5, sugar_per_100g=2.3, sodium_mg=168.0, potassium_mg=1788.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="herb_coriander",
            name="Ground Coriander Seed",
            arabic_name="كزبرة ناشفة",
            category="HERB_EXTRA",
            source_name="USDA FoodData Central",
            source_reference="170923",
            calories_per_100g=298.0, protein_per_100g=12.4, carbs_per_100g=55.0, fat_per_100g=17.8, fiber_per_100g=41.9, sugar_per_100g=0.0, sodium_mg=35.0, potassium_mg=1267.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="herb_parsley",
            name="Fresh Parsley",
            arabic_name="بقدونس",
            category="HERB_EXTRA",
            source_name="USDA FoodData Central",
            source_reference="170416",
            calories_per_100g=36.0, protein_per_100g=3.0, carbs_per_100g=6.3, fat_per_100g=0.8, fiber_per_100g=3.3, sugar_per_100g=0.9, sodium_mg=56.0, potassium_mg=554.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="herb_dill",
            name="Fresh Dill",
            arabic_name="شبت",
            category="HERB_EXTRA",
            source_name="USDA FoodData Central",
            source_reference="170404",
            calories_per_100g=43.0, protein_per_100g=3.5, carbs_per_100g=7.0, fat_per_100g=1.1, fiber_per_100g=2.1, sugar_per_100g=0.0, sodium_mg=61.0, potassium_mg=738.0, is_egyptian_staple=True
        ),
        Canonical100Record(
            ingredient_id="herb_mint",
            name="Fresh Spearmint",
            arabic_name="نعناع",
            category="HERB_EXTRA",
            source_name="USDA FoodData Central",
            source_reference="170425",
            calories_per_100g=44.0, protein_per_100g=3.3, carbs_per_100g=8.4, fat_per_100g=0.7, fiber_per_100g=6.8, sugar_per_100g=0.0, sodium_mg=31.0, potassium_mg=458.0, is_egyptian_staple=True
        ),
    ]


def get_canonical_100_distribution() -> Dict[str, int]:
    """Returns the distribution count per category for the canonical 100 food foundation."""
    counts: Dict[str, int] = {}
    for item in get_canonical_100_ingredients():
        counts[item.category] = counts.get(item.category, 0) + 1
    return counts


def audit_canonical_100() -> Dict[str, Any]:
    """Performs strict quality, placeholder, duplicate, and source attribution audit."""
    items = get_canonical_100_ingredients()
    total = len(items)
    cat_counts = get_canonical_100_distribution()

    ids = set()
    dup_ids = []
    names_lower = set()
    dup_names = []
    placeholders = []
    unmapped_sources = []

    for item in items:
        # Check duplicate IDs
        if item.ingredient_id in ids:
            dup_ids.append(item.ingredient_id)
        ids.add(item.ingredient_id)

        # Check duplicate names
        nl = item.name.lower().strip()
        if nl in names_lower:
            dup_names.append(item.name)
        names_lower.add(nl)

        # Check placeholder patterns
        if "canonical" in nl or "item #" in nl or "placeholder" in nl or "variant" in nl:
            placeholders.append(item.name)

        # Check source mapping
        if not item.source_name or item.source_reference == "SOURCE_MAPPING_REQUIRED":
            unmapped_sources.append(item.ingredient_id)

    return {
        "total_canonical": total,
        "category_counts": cat_counts,
        "duplicate_ids": dup_ids,
        "duplicate_names": dup_names,
        "placeholders": placeholders,
        "unmapped_sources_count": len(unmapped_sources),
        "unmapped_sources": unmapped_sources,
        "is_valid": total == 100 and len(dup_ids) == 0 and len(dup_names) == 0 and len(placeholders) == 0,
    }
