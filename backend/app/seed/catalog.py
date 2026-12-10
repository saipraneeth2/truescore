"""The synthetic MVP catalog: 60 fictional products in 12 subcategories.

Every brand, product and lab here is invented. Barcodes use the GS1 "20" prefix,
which is reserved for in-store numbering, so they cannot collide with real products.

Each spec also says how its genuine reviewers feel about it (quality), how often they
mention failures, breakage or price, and which fake-review patterns are planted on it.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

# Fake-review patterns planted in the dataset, each targeting one filter signal.
SOCKPUPPET = "sockpuppet"  # brand-new, unverified, single-review accounts
BURST = "burst"  # a flood of 5-star reviews inside about a day
TEMPLATE = "template"  # the same templated text with a word swapped
SPIKE = "spike"  # unverified 5-star flood on a product genuine buyers dislike
INCENTIVIZED = "incentivized"  # free product in exchange for a review
BRAND_LOYALIST = "brand_loyalist"  # accounts that review nothing but this brand
BOMB = "bomb"  # 1-star bombing of a competitor from new accounts in a burst

PATTERNS: tuple[str, ...] = (SOCKPUPPET, BURST, TEMPLATE, SPIKE, INCENTIVIZED, BRAND_LOYALIST, BOMB)

LABEL = "Manufacturer label"
LAB_PANEL = "Greyfield independent lab panel"
NOVA_PANEL = "Processing classification panel"
REFERENCE_TABLE = "Reference serving-size table"
SPEC_SHEET = "Manufacturer spec sheet"
TEARDOWN = "Ironwood teardown report"
REPAIR_REGISTRY = "Repairability index registry"
WARRANTY_TERMS = "Published warranty terms"
SUPPORT_DIRECTORY = "Support channel directory"
SERVICE_REGISTRY = "Brand service registry"
CPU_LAB = "Northbridge Test Lab"
DISPLAY_LAB = "Lumen Display Lab"
BATTERY_LAB = "CellCycle Battery Lab"
AUDIO_LAB = "Resonance Audio Lab"


@dataclass(frozen=True)
class BrandSpec:
    name: str
    resolution_rate: float
    response_hours: float


@dataclass(frozen=True)
class ProductSpec:
    key: str
    name: str
    brand: str
    category: str
    subcategory: str
    noun: str
    price: float
    description: str
    attributes: Mapping[str, Any]
    field_sources: Mapping[str, tuple[str, ...]]
    quality: float
    popularity: float = 1.0
    plan: tuple[tuple[str, int], ...] = ()
    problem_rate: float = 0.0
    value_positive: float = 0.25
    value_negative: float = 0.1
    genuine_ratings: tuple[int, ...] | None = None
    launched_days_ago: int | None = None
    omit: tuple[str, ...] = field(default=())


BRANDS: tuple[BrandSpec, ...] = (
    BrandSpec("Northfield Mills", 0.91, 20),
    BrandSpec("Sunny Bowl", 0.72, 70),
    BrandSpec("Hearthfield Pantry", 0.88, 30),
    BrandSpec("Alpine Dairy Co.", 0.93, 16),
    BrandSpec("Meadowlark Farms", 0.69, 96),
    BrandSpec("Green Lagoon", 0.86, 36),
    BrandSpec("Crisp & Co.", 0.84, 40),
    BrandSpec("Crunchtown", 0.61, 120),
    BrandSpec("Nonna Rosa", 0.9, 24),
    BrandSpec("Casa Verde", 0.74, 60),
    BrandSpec("Voltix", 0.78, 48),
    BrandSpec("Kestrin", 0.94, 10),
    BrandSpec("Corvane", 0.71, 72),
    BrandSpec("Quillon", 0.8, 36),
    BrandSpec("Echoline", 0.52, 140),
    BrandSpec("Lumora", 0.89, 18),
    BrandSpec("Fernwood", 0.92, 14),
    BrandSpec("Pure Ridge", 0.87, 22),
    BrandSpec("Silkroot", 0.76, 50),
    BrandSpec("Glowmere", 0.58, 110),
    BrandSpec("Enamelle", 0.85, 30),
    BrandSpec("Fresh Arc", 0.8, 40),
    BrandSpec("Solace Sun", 0.73, 64),
)


# --- Food ----------------------------------------------------------------------------

FOOD_SOURCES: Mapping[str, tuple[str, ...]] = {
    "additives": (LABEL,),
    "ingredients": (LABEL,),
    "nova_group": (NOVA_PANEL,),
    "nutrition_per_100g": (LABEL, LAB_PANEL),
    "allergen_statement": (LABEL,),
    "allergens": (LABEL,),
    "serving_size_g": (LABEL,),
    "reference_serving_g": (REFERENCE_TABLE,),
    "net_weight_g": (LABEL,),
    "servings_per_container": (LABEL,),
}


def ing(name: str, whole: bool = False, origin: str | None = None, organic: bool = False) -> dict[str, Any]:
    return {"name": name, "whole_food": whole, "origin": origin, "organic": organic}


def add(code: str, name: str, risk: str) -> dict[str, str]:
    return {"code": code, "name": name, "risk": risk}


def nutrition(kcal: float, protein: float, fiber: float, sugars: float, sat_fat: float, sodium: float) -> dict[str, float]:
    return {
        "energy_kcal": kcal,
        "protein_g": protein,
        "fiber_g": fiber,
        "sugars_g": sugars,
        "saturated_fat_g": sat_fat,
        "sodium_mg": sodium,
    }


def food(
    key: str,
    name: str,
    brand: str,
    subcategory: str,
    noun: str,
    price: float,
    *,
    nova: int,
    nutrients: dict[str, float],
    ingredients: Sequence[dict[str, Any]],
    additives: Sequence[dict[str, str]],
    allergen_statement: str,
    allergens: Sequence[str],
    serving: float,
    reference: float,
    net: float,
    servings: float,
    quality: float,
    description: str,
    **extra: Any,
) -> ProductSpec:
    attributes: dict[str, Any] = {
        "additives": list(additives),
        "ingredients": list(ingredients),
        "nova_group": nova,
        "nutrition_per_100g": nutrients,
        "allergen_statement": allergen_statement,
        "allergens": list(allergens),
        "serving_size_g": serving,
        "reference_serving_g": reference,
        "net_weight_g": net,
        "servings_per_container": servings,
    }
    omit: tuple[str, ...] = tuple(extra.pop("omit", ()))
    for missing in omit:
        attributes.pop(missing, None)
    return ProductSpec(
        key=key,
        name=name,
        brand=brand,
        category="food",
        subcategory=subcategory,
        noun=noun,
        price=price,
        description=description,
        attributes=attributes,
        field_sources={k: v for k, v in FOOD_SOURCES.items() if k in attributes},
        quality=quality,
        omit=omit,
        **extra,
    )


FOOD: tuple[ProductSpec, ...] = (
    food(
        "oat-harvest-rolled-oats", "Oat Harvest Rolled Oats", "Northfield Mills", "Breakfast cereal", "oats", 4.29,
        nova=1, nutrients=nutrition(379, 13.2, 10.1, 1.0, 1.2, 6),
        ingredients=[ing("Whole grain rolled oats", True, "Canada", True)], additives=[],
        allergen_statement="complete", allergens=["oats", "may contain wheat"],
        serving=40, reference=40, net=1000, servings=25, quality=4.5, popularity=1.4,
        value_positive=0.35, value_negative=0.05,
        description="Single-ingredient organic rolled oats.",
    ),
    food(
        "choco-crunch-puffs", "Choco Crunch Puffs", "Sunny Bowl", "Breakfast cereal", "cereal", 3.99,
        nova=4, nutrients=nutrition(392, 6.0, 3.2, 34.0, 2.1, 310),
        ingredients=[
            ing("Corn flour"), ing("Sugar"), ing("Cocoa powder", origin="Ghana"), ing("Palm oil"),
            ing("Glucose syrup"), ing("Salt"),
        ],
        additives=[
            add("E150d", "Sulphite ammonia caramel", "moderate"), add("E471", "Mono- and diglycerides", "low"),
            add("E320", "Butylated hydroxyanisole", "high"), add("E330", "Citric acid", "low"),
        ],
        allergen_statement="partial", allergens=["milk"],
        serving=27, reference=40, net=500, servings=18, quality=3.1, popularity=1.2,
        plan=((TEMPLATE, 8), (SOCKPUPPET, 5)), value_positive=0.1, value_negative=0.25,
        description="Chocolate-flavoured corn puffs.",
    ),
    food(
        "ancient-grain-granola", "Ancient Grain Granola", "Hearthfield Pantry", "Breakfast cereal", "granola", 6.49,
        nova=3, nutrients=nutrition(450, 10.0, 7.0, 18.0, 3.5, 60),
        ingredients=[], additives=[add("E306", "Tocopherols", "low")],
        allergen_statement="complete", allergens=["almonds", "may contain peanuts"],
        serving=45, reference=45, net=340, servings=7.5, quality=4.2,
        omit=("ingredients",),
        description="Baked granola with quinoa, amaranth and almonds. The maker has not published its ingredient list.",
    ),
    food(
        "honey-frosted-flakes", "Honey Frosted Flakes", "Sunny Bowl", "Breakfast cereal", "cereal", 3.79,
        nova=4, nutrients=nutrition(380, 5.5, 2.5, 30.0, 0.4, 420),
        ingredients=[ing("Milled corn"), ing("Sugar"), ing("Honey", True, "USA"), ing("Barley malt flavouring"), ing("Salt")],
        additives=[add("E321", "Butylated hydroxytoluene", "moderate"), add("E150a", "Plain caramel", "low")],
        allergen_statement="complete", allergens=["barley"],
        serving=30, reference=30, net=510, servings=17, quality=3.6,
        description="Corn flakes with a honey-sugar coating.",
    ),
    food(
        "bran-berry-clusters", "Bran & Berry Clusters", "Northfield Mills", "Breakfast cereal", "cereal", 4.89,
        nova=3, nutrients=nutrition(360, 9.5, 12.0, 16.0, 0.8, 190),
        ingredients=[
            ing("Wheat bran", True, "USA"), ing("Whole grain oats", True, "Canada"),
            ing("Dried cranberries", True, "USA"), ing("Sugar"), ing("Honey", True),
        ],
        additives=[add("E306", "Tocopherols", "low")],
        allergen_statement="complete", allergens=["wheat", "oats"],
        serving=40, reference=40, net=400, servings=10, quality=4.1,
        description="High-fibre bran clusters with cranberries.",
    ),
    food(
        "plain-greek-yogurt", "Plain Greek Yogurt 2%", "Alpine Dairy Co.", "Yogurt", "yogurt", 5.49,
        nova=1, nutrients=nutrition(73, 10.0, 0, 4.0, 1.3, 36),
        ingredients=[ing("Cultured milk", True, "Vermont, USA"), ing("Live active cultures", True)], additives=[],
        allergen_statement="complete", allergens=["milk"],
        serving=170, reference=170, net=907, servings=5.3, quality=4.6, popularity=1.3,
        value_positive=0.3, value_negative=0.08,
        description="Strained plain yogurt with two ingredients.",
    ),
    food(
        "strawberry-swirl-cup", "Strawberry Swirl Yogurt Cup", "Meadowlark Farms", "Yogurt", "yogurt", 1.29,
        nova=4, nutrients=nutrition(105, 3.2, 0.3, 15.0, 1.1, 55),
        ingredients=[ing("Milk", True), ing("Sugar"), ing("Strawberries", True), ing("Modified corn starch"), ing("Natural flavour")],
        additives=[add("E1442", "Modified starch", "low"), add("E120", "Carmine", "moderate"), add("E202", "Potassium sorbate", "low")],
        allergen_statement="complete", allergens=["milk"],
        serving=150, reference=170, net=150, servings=1, quality=3.4,
        plan=((INCENTIVIZED, 6),),
        description="Sweetened strawberry yogurt cup.",
    ),
    food(
        "vanilla-bean-skyr", "Vanilla Bean Skyr", "Alpine Dairy Co.", "Yogurt", "skyr", 2.19,
        nova=3, nutrients=nutrition(82, 9.8, 0, 7.0, 0.1, 50),
        ingredients=[ing("Skim milk", True, "Wisconsin, USA"), ing("Cane sugar"), ing("Vanilla bean", True, "Madagascar"), ing("Live cultures", True)],
        additives=[],
        allergen_statement="complete", allergens=["milk"],
        serving=150, reference=170, net=150, servings=1, quality=4.4,
        description="Icelandic-style strained yogurt with real vanilla.",
    ),
    food(
        "kids-fruit-tubes", "Kids Fruit Yogurt Tubes", "Meadowlark Farms", "Yogurt", "yogurt tubes", 3.49,
        nova=4, nutrients=nutrition(110, 2.5, 0, 13.5, 1.0, 45),
        ingredients=[ing("Cultured milk"), ing("Sugar"), ing("Fruit puree concentrate"), ing("Modified corn starch"), ing("Gelatin")],
        additives=[
            add("E1442", "Modified starch", "low"), add("E129", "Allura red", "high"),
            add("E202", "Potassium sorbate", "low"), add("E331", "Sodium citrate", "low"),
        ],
        allergen_statement="partial", allergens=["milk"],
        serving=56, reference=113, net=448, servings=8, quality=1.7,
        genuine_ratings=(1, 1, 1, 1, 1, 1, 1, 2, 2, 3),
        plan=((SPIKE, 18),), value_positive=0.05, value_negative=0.4,
        description="Squeezable sweetened yogurt tubes for lunchboxes.",
    ),
    food(
        "coconut-cultured-yogurt", "Coconut Cultured Yogurt", "Green Lagoon", "Yogurt", "yogurt", 2.49,
        nova=3, nutrients=nutrition(120, 1.0, 1.5, 6.0, 9.5, 20),
        ingredients=[ing("Coconut cream", True, "Sri Lanka", True), ing("Water"), ing("Tapioca starch"), ing("Live cultures", True)],
        additives=[add("E415", "Xanthan gum", "low")],
        allergen_statement="complete", allergens=["coconut"],
        serving=150, reference=170, net=150, servings=1, quality=3.9,
        description="Dairy-free cultured coconut yogurt.",
    ),
    food(
        "sea-salt-kettle-chips", "Sea Salt Kettle Chips", "Crisp & Co.", "Chips and crisps", "chips", 3.99,
        nova=3, nutrients=nutrition(510, 6.5, 4.5, 0.5, 2.5, 420),
        ingredients=[ing("Potatoes", True, "Idaho, USA"), ing("Sunflower oil", origin="USA"), ing("Sea salt", origin="France")],
        additives=[],
        allergen_statement="complete", allergens=[],
        serving=28, reference=30, net=226, servings=8, quality=4.4, popularity=1.3,
        description="Three-ingredient kettle-cooked potato chips.",
    ),
    food(
        "cheddar-wave-puffs", "Cheddar Wave Puffs", "Crunchtown", "Chips and crisps", "snack", 2.99,
        nova=4, nutrients=nutrition(560, 5.5, 1.5, 3.5, 6.5, 780),
        ingredients=[ing("Corn meal"), ing("Vegetable oil"), ing("Whey"), ing("Cheddar cheese powder"), ing("Salt"), ing("Maltodextrin")],
        additives=[
            add("E621", "Monosodium glutamate", "moderate"), add("E110", "Sunset yellow", "high"),
            add("E102", "Tartrazine", "high"), add("E551", "Silicon dioxide", "low"),
        ],
        allergen_statement="partial", allergens=["milk"],
        serving=21, reference=30, net=255, servings=9, quality=2.9,
        plan=((BURST, 12),), value_positive=0.15, value_negative=0.2,
        description="Cheese-flavoured corn puffs.",
    ),
    food(
        "baked-lentil-chips", "Baked Lentil Chips", "Hearthfield Pantry", "Chips and crisps", "chips", 4.49,
        nova=3, nutrients=nutrition(430, 18.0, 7.0, 2.5, 1.0, 380),
        ingredients=[ing("Red lentil flour", True, "Saskatchewan, Canada"), ing("Rice flour"), ing("Sunflower oil"), ing("Sea salt"), ing("Rosemary", True)],
        additives=[],
        allergen_statement="complete", allergens=["may contain sesame"],
        serving=30, reference=30, net=142, servings=4.7, quality=4.2,
        description="Baked chips made mostly from red lentil flour.",
    ),
    food(
        "bbq-ridge-chips", "BBQ Ridge Potato Chips", "Crunchtown", "Chips and crisps", "chips", 3.49,
        nova=4, nutrients=nutrition(520, 6.0, 4.0, 6.0, 3.5, 600),
        ingredients=[ing("Potatoes", True), ing("Vegetable oil"), ing("Sugar"), ing("Salt"), ing("Dextrose"), ing("Paprika", True), ing("Smoke flavouring")],
        additives=[add("E621", "Monosodium glutamate", "moderate"), add("E631", "Disodium inosinate", "low"), add("E150c", "Ammonia caramel", "moderate")],
        allergen_statement="complete", allergens=[],
        serving=28, reference=30, net=220, servings=8, quality=3.7,
        description="Ridged potato chips with barbecue seasoning.",
    ),
    food(
        "seaweed-rice-crisps", "Seaweed Rice Crisps", "Green Lagoon", "Chips and crisps", "crisps", 3.29,
        nova=3, nutrients=nutrition(470, 7.5, 3.0, 4.0, 1.8, 520),
        ingredients=[ing("Brown rice", True, "California, USA", True), ing("Seaweed", True, "South Korea", True), ing("Sunflower oil"), ing("Sea salt")],
        additives=[],
        allergen_statement="complete", allergens=[],
        serving=30, reference=30, net=100, servings=3.3, quality=4.0,
        description="Organic brown-rice crisps with roasted seaweed.",
    ),
    food(
        "marinara-classico", "Marinara Classico", "Nonna Rosa", "Pasta sauce", "sauce", 5.99,
        nova=3, nutrients=nutrition(55, 1.6, 2.2, 4.5, 0.4, 380),
        ingredients=[
            ing("Tomatoes", True, "Italy"), ing("Olive oil", origin="Italy"), ing("Onions", True, "Italy"),
            ing("Garlic", True), ing("Basil", True), ing("Salt"),
        ],
        additives=[],
        allergen_statement="complete", allergens=[],
        serving=125, reference=125, net=680, servings=5.5, quality=4.5, popularity=1.2,
        description="Slow-simmered tomato sauce with no added sugar.",
    ),
    food(
        "four-cheese-alfredo", "Four Cheese Alfredo", "Casa Verde", "Pasta sauce", "sauce", 4.49,
        nova=4, nutrients=nutrition(140, 3.0, 0.2, 1.5, 7.5, 650),
        ingredients=[ing("Water"), ing("Cream", True), ing("Parmesan", True, "Italy"), ing("Romano"), ing("Butter", True), ing("Modified corn starch"), ing("Cheese blend")],
        additives=[add("E1442", "Modified starch", "low"), add("E415", "Xanthan gum", "low"), add("E339", "Sodium phosphate", "moderate")],
        allergen_statement="complete", allergens=["milk"],
        serving=62, reference=125, net=425, servings=7, quality=3.4,
        plan=((BRAND_LOYALIST, 8),),
        description="Creamy jarred alfredo with four cheeses.",
    ),
    food(
        "roasted-garlic-sauce", "Roasted Garlic Tomato Sauce", "Nonna Rosa", "Pasta sauce", "sauce", 5.49,
        nova=3, nutrients=nutrition(60, 1.8, 2.0, 6.0, 0.3, 430),
        ingredients=[ing("Tomatoes", True, "Italy"), ing("Roasted garlic", True, "Spain"), ing("Olive oil"), ing("Sugar"), ing("Salt"), ing("Oregano", True)],
        additives=[add("E330", "Citric acid", "low")],
        allergen_statement="complete", allergens=[],
        serving=125, reference=125, net=680, servings=5.5, quality=4.3,
        description="Tomato sauce with slow-roasted garlic.",
    ),
    food(
        "spicy-arrabbiata", "Spicy Arrabbiata", "Casa Verde", "Pasta sauce", "sauce", 3.99,
        nova=3, nutrients=nutrition(70, 1.5, 1.8, 8.5, 0.5, 520),
        ingredients=[ing("Tomato puree"), ing("Water"), ing("Sugar"), ing("Soybean oil"), ing("Chilli flakes", True), ing("Salt"), ing("Garlic powder")],
        additives=[add("E330", "Citric acid", "low"), add("E202", "Potassium sorbate", "low")],
        allergen_statement="complete", allergens=["soy"],
        serving=125, reference=125, net=680, servings=5.5, quality=3.6,
        description="Chilli tomato sauce.",
    ),
    food(
        "organic-basil-passata", "Organic Basil Passata", "Green Lagoon", "Pasta sauce", "passata", 4.29,
        nova=2, nutrients=nutrition(32, 1.4, 1.6, 3.8, 0.0, 15),
        ingredients=[ing("Tomatoes", True, "Puglia, Italy", True), ing("Basil", True, "Italy", True)],
        additives=[],
        allergen_statement="complete", allergens=[],
        serving=125, reference=125, net=690, servings=5.5, quality=4.4,
        description="Strained organic tomatoes with basil, nothing else.",
    ),
)


# --- Electronics ---------------------------------------------------------------------

ELECTRONICS_SOURCES: Mapping[str, tuple[str, ...]] = {
    "components": (SPEC_SHEET, TEARDOWN),
    "build_materials": (SPEC_SHEET, TEARDOWN),
    "repairability_index": (REPAIR_REGISTRY,),
    "warranty_months": (WARRANTY_TERMS,),
    "software_update_years": (WARRANTY_TERMS,),
    "support_channels": (SUPPORT_DIRECTORY,),
}


def bench(lab: str, metric: str, percentile: float) -> dict[str, Any]:
    return {"source": lab, "metric": metric, "percentile": percentile}


def device(
    key: str,
    name: str,
    brand: str,
    subcategory: str,
    noun: str,
    price: float,
    *,
    components: dict[str, str],
    benchmarks: Sequence[dict[str, Any]],
    materials: dict[str, str],
    repairability: float,
    warranty_months: int,
    update_years: int,
    channels: Sequence[str],
    quality: float,
    description: str,
    **extra: Any,
) -> ProductSpec:
    attributes: dict[str, Any] = {
        "components": components,
        "benchmarks": list(benchmarks),
        "build_materials": materials,
        "repairability_index": repairability,
        "warranty_months": warranty_months,
        "software_update_years": update_years,
        "support_channels": list(channels),
    }
    omit: tuple[str, ...] = tuple(extra.pop("omit", ()))
    for missing in omit:
        attributes.pop(missing, None)
    return ProductSpec(
        key=key,
        name=name,
        brand=brand,
        category="electronics",
        subcategory=subcategory,
        noun=noun,
        price=price,
        description=description,
        attributes=attributes,
        field_sources={k: v for k, v in ELECTRONICS_SOURCES.items() if k in attributes},
        quality=quality,
        omit=omit,
        **extra,
    )


ELECTRONICS: tuple[ProductSpec, ...] = (
    device(
        "voltix-nova-12", "Voltix Nova 12", "Voltix", "Smartphones", "phone", 799,
        components={"chipset": "flagship", "panel": "flagship", "battery_cell": "upper_mid", "storage": "flagship"},
        benchmarks=[bench(CPU_LAB, "CPU multi-core", 91), bench(DISPLAY_LAB, "Colour accuracy", 88), bench(BATTERY_LAB, "Battery endurance", 72)],
        materials={"frame": "aluminum", "back": "gorilla_glass"}, repairability=6.2,
        warranty_months=24, update_years=6, channels=["chat", "phone", "store"],
        quality=4.4, popularity=1.5, problem_rate=0.05,
        description="6.4-inch flagship phone.",
    ),
    device(
        "voltix-nova-12-lite", "Voltix Nova 12 Lite", "Voltix", "Smartphones", "phone", 449,
        components={"chipset": "mid", "panel": "upper_mid", "battery_cell": "upper_mid", "storage": "mid"},
        benchmarks=[bench(CPU_LAB, "CPU multi-core", 58), bench(DISPLAY_LAB, "Colour accuracy", 70), bench(BATTERY_LAB, "Battery endurance", 81)],
        materials={"frame": "aluminum", "back": "polycarbonate"}, repairability=7.0,
        warranty_months=12, update_years=4, channels=["chat", "phone"],
        quality=4.0, problem_rate=0.06, plan=((SOCKPUPPET, 6),),
        description="Mid-range version of the Nova 12.",
    ),
    device(
        "kestrin-phone-x", "Kestrin Phone X", "Kestrin", "Smartphones", "phone", 699,
        components={"chipset": "flagship", "panel": "upper_mid", "battery_cell": "flagship", "storage": "upper_mid"},
        benchmarks=[bench(CPU_LAB, "CPU multi-core", 86), bench(DISPLAY_LAB, "Colour accuracy", 80), bench(BATTERY_LAB, "Battery endurance", 90)],
        materials={"frame": "stainless_steel", "back": "glass"}, repairability=7.5,
        warranty_months=36, update_years=7, channels=["chat", "phone", "store"],
        quality=4.6, popularity=1.3, problem_rate=0.03, plan=((BOMB, 10),),
        description="Long-support phone with a modular battery.",
    ),
    device(
        "corvane-one-pro", "Corvane One Pro", "Corvane", "Smartphones", "phone", 899,
        components={"chipset": "flagship", "panel": "flagship", "battery_cell": "mid", "storage": "flagship"},
        benchmarks=[bench(CPU_LAB, "CPU multi-core", 94), bench(DISPLAY_LAB, "Colour accuracy", 85), bench(BATTERY_LAB, "Battery endurance", 48)],
        materials={"frame": "titanium", "back": "ceramic"}, repairability=3.1,
        warranty_months=12, update_years=3, channels=["chat"],
        quality=3.6, problem_rate=0.18,
        description="Titanium flagship with a fast chip and a small battery.",
    ),
    device(
        "quillon-s3", "Quillon S3", "Quillon", "Smartphones", "phone", 299,
        components={"chipset": "entry", "panel": "mid", "battery_cell": "mid", "storage": "entry"},
        benchmarks=[bench(CPU_LAB, "CPU multi-core", 31), bench(DISPLAY_LAB, "Colour accuracy", 45)],
        materials={"frame": "plastic", "back": "plastic"}, repairability=8.4,
        warranty_months=12, update_years=3, channels=["chat", "phone"],
        quality=3.5, problem_rate=0.08,
        description="Budget phone built to be repaired.",
    ),
    device(
        "kestrin-buds-pro", "Kestrin Buds Pro", "Kestrin", "Wireless earbuds", "earbuds", 179,
        components={"chipset": "flagship", "battery_cell": "upper_mid"},
        benchmarks=[bench(AUDIO_LAB, "Noise cancelling", 88), bench(AUDIO_LAB, "Tonal accuracy", 84), bench(BATTERY_LAB, "Battery endurance", 70)],
        materials={"shell": "polycarbonate", "case": "polycarbonate"}, repairability=2.0,
        warranty_months=24, update_years=3, channels=["chat", "phone", "store"],
        quality=4.4, popularity=1.2, problem_rate=0.05,
        description="Noise-cancelling earbuds.",
    ),
    device(
        "echoline-air-2", "Echoline Air 2", "Echoline", "Wireless earbuds", "earbuds", 129,
        components={"chipset": "mid", "battery_cell": "entry"},
        benchmarks=[bench(AUDIO_LAB, "Tonal accuracy", 52), bench(BATTERY_LAB, "Battery endurance", 38)],
        materials={"shell": "plastic", "case": "plastic"}, repairability=1.0,
        warranty_months=12, update_years=1, channels=["chat"],
        quality=2.6, problem_rate=0.3, genuine_ratings=(2, 3, 1, 2),
        plan=((SOCKPUPPET, 12), (TEMPLATE, 8), (BURST, 8)),
        description="Budget earbuds sold mostly through paid promotion.",
    ),
    device(
        "corvane-pods", "Corvane Pods", "Corvane", "Wireless earbuds", "earbuds", 99,
        components={"chipset": "mid", "battery_cell": "mid"},
        benchmarks=[bench(AUDIO_LAB, "Tonal accuracy", 61), bench(BATTERY_LAB, "Battery endurance", 66)],
        materials={"shell": "polycarbonate", "case": "polycarbonate"}, repairability=2.5,
        warranty_months=12, update_years=2, channels=["chat", "phone"],
        quality=3.8, problem_rate=0.1,
        description="Everyday earbuds with a compact case.",
    ),
    device(
        "voltix-sound-buds", "Voltix Sound Buds", "Voltix", "Wireless earbuds", "earbuds", 79,
        components={"chipset": "entry", "battery_cell": "mid"},
        benchmarks=[bench(AUDIO_LAB, "Tonal accuracy", 40), bench(BATTERY_LAB, "Battery endurance", 55)],
        materials={"shell": "plastic", "case": "plastic"}, repairability=1.5,
        warranty_months=12, update_years=1, channels=["chat"],
        quality=2.7, popularity=0.9, problem_rate=0.22, plan=((TEMPLATE, 10), (BURST, 10)),
        description="Entry-level earbuds.",
    ),
    device(
        "quillon-beats-mini", "Quillon Beats Mini", "Quillon", "Wireless earbuds", "earbuds", 49,
        components={"chipset": "entry", "battery_cell": "entry"},
        benchmarks=[bench(AUDIO_LAB, "Tonal accuracy", 34), bench(BATTERY_LAB, "Battery endurance", 47)],
        materials={"shell": "plastic", "case": "plastic"}, repairability=3.0,
        warranty_months=6, update_years=0, channels=["chat"],
        quality=3.2, problem_rate=0.12,
        description="Low-cost earbuds for the gym bag.",
    ),
    device(
        "kestrin-book-14", "Kestrin Book 14", "Kestrin", "Laptops", "laptop", 1199,
        components={"chipset": "upper_mid", "panel": "upper_mid", "battery_cell": "flagship", "storage": "flagship"},
        benchmarks=[bench(CPU_LAB, "CPU multi-core", 78), bench(DISPLAY_LAB, "Colour accuracy", 82), bench(BATTERY_LAB, "Battery endurance", 93)],
        materials={"chassis": "aluminum", "lid": "aluminum"}, repairability=6.8,
        warranty_months=24, update_years=6, channels=["chat", "phone", "store"],
        quality=4.5, popularity=1.2, problem_rate=0.04,
        description="14-inch all-day laptop.",
    ),
    device(
        "corvane-slate-13", "Corvane Slate 13", "Corvane", "Laptops", "laptop", 949,
        components={"chipset": "upper_mid", "panel": "upper_mid", "battery_cell": "upper_mid", "storage": "upper_mid"},
        benchmarks=[bench(CPU_LAB, "CPU multi-core", 70), bench(DISPLAY_LAB, "Colour accuracy", 76), bench(BATTERY_LAB, "Battery endurance", 79)],
        materials={"chassis": "aluminum", "lid": "aluminum"}, repairability=4.2,
        warranty_months=12, update_years=4, channels=["chat", "phone"],
        quality=4.1, problem_rate=0.06, plan=((INCENTIVIZED, 6),),
        description="Thin 13-inch laptop.",
    ),
    device(
        "voltix-forge-16", "Voltix Forge 16", "Voltix", "Laptops", "laptop", 1599,
        components={"chipset": "flagship", "panel": "flagship", "battery_cell": "mid", "storage": "flagship"},
        benchmarks=[bench(CPU_LAB, "CPU multi-core", 96), bench(DISPLAY_LAB, "Colour accuracy", 87), bench(BATTERY_LAB, "Battery endurance", 35)],
        materials={"chassis": "aluminum", "lid": "plastic"}, repairability=5.5,
        warranty_months=12, update_years=3, channels=["chat"],
        quality=3.7, problem_rate=0.28,
        description="16-inch gaming laptop.",
    ),
    device(
        "quillon-note-air", "Quillon Note Air", "Quillon", "Laptops", "laptop", 749,
        components={"chipset": "mid", "panel": "upper_mid", "battery_cell": "upper_mid", "storage": "mid"},
        benchmarks=[],
        materials={"chassis": "plastic", "lid": "aluminum"}, repairability=6.0,
        warranty_months=12, update_years=4, channels=["chat", "phone"],
        quality=3.9, problem_rate=0.07, omit=("benchmarks",),
        description="Lightweight laptop. No independent lab has benchmarked it yet.",
    ),
    device(
        "lumora-pro-15", "Lumora Pro 15", "Lumora", "Laptops", "laptop", 1399,
        components={"chipset": "flagship", "panel": "upper_mid", "battery_cell": "upper_mid", "storage": "flagship"},
        benchmarks=[bench(CPU_LAB, "CPU multi-core", 88), bench(DISPLAY_LAB, "Colour accuracy", 91), bench(BATTERY_LAB, "Battery endurance", 74)],
        materials={"chassis": "aluminum", "lid": "aluminum"}, repairability=3.5,
        warranty_months=24, update_years=5, channels=["chat", "phone", "store"],
        quality=4.3, problem_rate=0.07,
        description="15-inch laptop for creative work.",
    ),
    device(
        "corvane-watch-3", "Corvane Watch 3", "Corvane", "Smartwatches", "watch", 349,
        components={"chipset": "upper_mid", "panel": "flagship", "battery_cell": "mid"},
        benchmarks=[bench(CPU_LAB, "App launch speed", 75), bench(DISPLAY_LAB, "Outdoor brightness", 86), bench(BATTERY_LAB, "Battery endurance", 50)],
        materials={"case": "aluminum", "band": "fabric"}, repairability=2.2,
        warranty_months=12, update_years=4, channels=["chat", "phone"],
        quality=4.0, problem_rate=0.06,
        description="Smartwatch with an always-on display.",
    ),
    device(
        "kestrin-fit-band", "Kestrin Fit Band", "Kestrin", "Smartwatches", "fitness band", 129,
        components={"chipset": "entry", "panel": "mid", "battery_cell": "upper_mid"},
        benchmarks=[bench(CPU_LAB, "App launch speed", 30), bench(BATTERY_LAB, "Battery endurance", 89)],
        materials={"case": "polycarbonate", "band": "plastic"}, repairability=2.0,
        warranty_months=12, update_years=2, channels=["chat"],
        quality=4.1, problem_rate=0.05,
        description="Slim fitness band with a two-week battery.",
    ),
    device(
        "voltix-pulse", "Voltix Pulse", "Voltix", "Smartwatches", "watch", 249,
        components={"chipset": "mid", "panel": "upper_mid", "battery_cell": "mid"},
        benchmarks=[bench(CPU_LAB, "App launch speed", 55), bench(DISPLAY_LAB, "Outdoor brightness", 72), bench(BATTERY_LAB, "Battery endurance", 61)],
        materials={"case": "stainless_steel", "band": "plastic"}, repairability=3.0,
        warranty_months=24, update_years=3, channels=["chat", "phone"],
        quality=3.8, problem_rate=0.09,
        description="Steel-cased smartwatch.",
    ),
    device(
        "lumora-track", "Lumora Track", "Lumora", "Smartwatches", "watch", 199,
        components={"chipset": "mid", "panel": "upper_mid", "battery_cell": "upper_mid"},
        benchmarks=[bench(CPU_LAB, "App launch speed", 50), bench(DISPLAY_LAB, "Outdoor brightness", 74), bench(BATTERY_LAB, "Battery endurance", 77)],
        materials={"case": "aluminum", "band": "fabric"}, repairability=3.4,
        warranty_months=24, update_years=4, channels=["chat", "phone", "store"],
        quality=4.2, problem_rate=0.04, plan=((BRAND_LOYALIST, 8),),
        description="GPS sports watch.",
    ),
    device(
        "echoline-watch-s", "Echoline Watch S", "Echoline", "Smartwatches", "watch", 89,
        components={"chipset": "entry", "panel": "entry", "battery_cell": "mid"},
        benchmarks=[bench(CPU_LAB, "App launch speed", 22), bench(DISPLAY_LAB, "Outdoor brightness", 35), bench(BATTERY_LAB, "Battery endurance", 58)],
        materials={"case": "plastic", "band": "plastic"}, repairability=1.8,
        warranty_months=6, update_years=1, channels=["chat"],
        quality=2.8, problem_rate=0.2,
        description="Budget smartwatch.",
    ),
)


# --- Personal care (scored by the generic fallback adapter) ----------------------------

CARE_SOURCES: Mapping[str, tuple[str, ...]] = {
    "size": (LABEL,),
    "key_ingredients": (LABEL,),
    "fragrance_free": (LABEL,),
}


def care(
    key: str,
    name: str,
    brand: str,
    subcategory: str,
    noun: str,
    price: float,
    *,
    size: str,
    key_ingredients: Sequence[str],
    fragrance_free: bool,
    quality: float,
    description: str,
    **extra: Any,
) -> ProductSpec:
    return ProductSpec(
        key=key,
        name=name,
        brand=brand,
        category="personal_care",
        subcategory=subcategory,
        noun=noun,
        price=price,
        description=description,
        attributes={"size": size, "key_ingredients": list(key_ingredients), "fragrance_free": fragrance_free},
        field_sources=CARE_SOURCES,
        quality=quality,
        **extra,
    )


PERSONAL_CARE: tuple[ProductSpec, ...] = (
    care("daily-moisture-shampoo", "Daily Moisture Shampoo", "Fernwood", "Shampoo", "shampoo", 8.99,
         size="400 ml", key_ingredients=["Glycerin", "Oat extract"], fragrance_free=False, quality=4.2,
         popularity=1.2, problem_rate=0.04, value_positive=0.35, value_negative=0.08,
         description="Gentle everyday shampoo."),
    care("clarifying-mint-shampoo", "Clarifying Mint Shampoo", "Pure Ridge", "Shampoo", "shampoo", 11.49,
         size="300 ml", key_ingredients=["Peppermint oil", "Salicylic acid"], fragrance_free=False, quality=4.0,
         problem_rate=0.05, value_positive=0.25, value_negative=0.15,
         description="Weekly clarifying shampoo."),
    care("argan-repair-shampoo", "Argan Repair Shampoo", "Silkroot", "Shampoo", "shampoo", 16.99,
         size="250 ml", key_ingredients=["Argan oil", "Keratin"], fragrance_free=False, quality=3.3,
         problem_rate=0.12, value_positive=0.1, value_negative=0.35, plan=((TEMPLATE, 8),),
         description="Repair shampoo for dry, damaged hair."),
    care("volume-boost-shampoo", "Volume Boost Shampoo", "Glowmere", "Shampoo", "shampoo", 9.49,
         size="350 ml", key_ingredients=["Rice protein", "Biotin"], fragrance_free=False, quality=1.6,
         problem_rate=0.15, value_positive=0.05, value_negative=0.5,
         genuine_ratings=(1, 1, 1, 1, 1, 1, 1, 1, 2, 2, 3), plan=((SPIKE, 16),),
         description="Volumising shampoo."),
    care("scalp-care-shampoo", "Scalp Care Shampoo", "Fernwood", "Shampoo", "shampoo", 12.99,
         size="300 ml", key_ingredients=["Zinc pyrithione", "Tea tree oil"], fragrance_free=True, quality=4.3,
         genuine_ratings=(5, 4, 5, 4), launched_days_ago=30, value_positive=0.5, value_negative=0.0,
         description="Anti-dandruff shampoo, launched last month."),
    care("whitening-mint-toothpaste", "Whitening Mint Toothpaste", "Enamelle", "Toothpaste", "toothpaste", 4.99,
         size="100 ml", key_ingredients=["Hydrated silica", "Sodium fluoride"], fragrance_free=False, quality=3.2,
         problem_rate=0.03, value_positive=0.2, value_negative=0.2, plan=((BURST, 12),),
         description="Whitening toothpaste with fluoride."),
    care("sensitive-care-toothpaste", "Sensitive Care Toothpaste", "Enamelle", "Toothpaste", "toothpaste", 6.49,
         size="75 ml", key_ingredients=["Potassium nitrate", "Stannous fluoride"], fragrance_free=False, quality=4.5,
         popularity=1.2, problem_rate=0.02, value_positive=0.3, value_negative=0.1,
         description="Toothpaste for sensitive teeth."),
    care("herbal-fresh-toothpaste", "Herbal Fresh Toothpaste", "Fresh Arc", "Toothpaste", "toothpaste", 5.49,
         size="100 ml", key_ingredients=["Sodium fluoride", "Sage extract"], fragrance_free=False, quality=3.9,
         value_positive=0.3, value_negative=0.1,
         description="Herbal toothpaste with fluoride."),
    care("charcoal-detox-toothpaste", "Charcoal Detox Toothpaste", "Glowmere", "Toothpaste", "toothpaste", 7.99,
         size="75 ml", key_ingredients=["Activated charcoal"], fragrance_free=False, quality=2.9,
         problem_rate=0.08, value_positive=0.1, value_negative=0.4,
         description="Fluoride-free charcoal toothpaste."),
    care("kids-berry-toothpaste", "Kids Berry Toothpaste", "Pure Ridge", "Toothpaste", "toothpaste", 3.99,
         size="50 ml", key_ingredients=["Sodium fluoride"], fragrance_free=False, quality=4.3,
         value_positive=0.35, value_negative=0.05,
         description="Low-fluoride toothpaste for children."),
    care("daily-defense-spf50", "Daily Defense SPF 50 Lotion", "Solace Sun", "Sunscreen", "sunscreen", 13.99,
         size="150 ml", key_ingredients=["Avobenzone", "Octocrylene"], fragrance_free=False, quality=3.6,
         problem_rate=0.1, value_positive=0.2, value_negative=0.2, plan=((INCENTIVIZED, 8),),
         description="Broad-spectrum SPF 50 lotion."),
    care("mineral-spf30-stick", "Mineral SPF 30 Stick", "Fernwood", "Sunscreen", "sunscreen", 10.99,
         size="40 g", key_ingredients=["Zinc oxide"], fragrance_free=True, quality=4.3,
         value_positive=0.3, value_negative=0.1,
         description="Zinc mineral sunscreen stick."),
    care("sport-spf50-spray", "Sport SPF 50 Spray", "Solace Sun", "Sunscreen", "sunscreen", 12.49,
         size="200 ml", key_ingredients=["Homosalate", "Octisalate"], fragrance_free=False, quality=3.4,
         problem_rate=0.2, value_positive=0.15, value_negative=0.3,
         description="Water-resistant spray sunscreen."),
    care("tinted-spf40-fluid", "Tinted SPF 40 Fluid", "Silkroot", "Sunscreen", "sunscreen", 24.0,
         size="50 ml", key_ingredients=["Zinc oxide", "Iron oxides"], fragrance_free=True, quality=4.4,
         value_positive=0.15, value_negative=0.25,
         description="Lightweight tinted facial sunscreen."),
    care("kids-spf50-lotion", "Kids SPF 50 Lotion", "Pure Ridge", "Sunscreen", "sunscreen", 11.49,
         size="200 ml", key_ingredients=["Zinc oxide", "Titanium dioxide"], fragrance_free=True, quality=4.5,
         value_positive=0.3, value_negative=0.05,
         description="Mineral sunscreen for children."),
    care("cedar-fresh-deodorant", "Cedar Fresh Deodorant", "Fresh Arc", "Deodorant", "deodorant", 6.99,
         size="75 g", key_ingredients=["Cedarwood oil", "Baking soda"], fragrance_free=False, quality=3.5,
         value_positive=0.2, value_negative=0.15, plan=((BRAND_LOYALIST, 8),),
         description="Aluminium-free deodorant stick."),
    care("clay-detox-deodorant", "Clay Detox Deodorant", "Glowmere", "Deodorant", "deodorant", 9.99,
         size="70 g", key_ingredients=["Bentonite clay", "Charcoal"], fragrance_free=False, quality=3.2,
         problem_rate=0.1, value_positive=0.1, value_negative=0.3, plan=((SOCKPUPPET, 6),),
         description="Clay-based natural deodorant."),
    care("unscented-sensitive-deodorant", "Unscented Sensitive Deodorant", "Fernwood", "Deodorant", "deodorant", 7.49,
         size="70 g", key_ingredients=["Magnesium hydroxide"], fragrance_free=True, quality=4.3,
         value_positive=0.3, value_negative=0.08,
         description="Fragrance-free deodorant for sensitive skin."),
    care("sport-48h-antiperspirant", "Sport 48h Antiperspirant", "Pure Ridge", "Deodorant", "antiperspirant", 5.99,
         size="80 g", key_ingredients=["Aluminium zirconium"], fragrance_free=False, quality=4.0,
         value_positive=0.35, value_negative=0.05,
         description="Long-lasting antiperspirant."),
    care("aloe-roll-on", "Aloe Roll-On Deodorant", "Silkroot", "Deodorant", "deodorant", 8.49,
         size="50 ml", key_ingredients=["Aloe vera", "Glycerin"], fragrance_free=False, quality=3.8,
         problem_rate=0.12, value_positive=0.2, value_negative=0.15,
         description="Roll-on deodorant with aloe."),
)

PRODUCTS: tuple[ProductSpec, ...] = FOOD + ELECTRONICS + PERSONAL_CARE


def ean13(index: int) -> str:
    """A valid EAN-13 in the 20x in-store range for product number ``index``."""
    body = f"200000000{index:03d}"
    total = sum(int(digit) * (3 if position % 2 else 1) for position, digit in enumerate(body))
    return body + str((10 - total % 10) % 10)
