"""Tools for the Meal Planning Multi-Agent System.

All tools interact with ADK's ToolContext to read and persist state across agents.
"""

from typing import List, Dict, Optional, Any
from google.adk.tools import ToolContext

# Comprehensive culinary substitutions reference database
SUBSTITUTION_DATABASE = {
    # Dairy Substitutions
    "heavy cream": [
        {"substitute": "Full-fat coconut milk (canned)", "ratio": "1:1", "notes": "Rich texture, subtle coconut note in light sauces"},
        {"substitute": "Cashew cream (soaked cashews blended with water)", "ratio": "1:1", "notes": "Neutral flavor, velvety consistency"}
    ],
    "butter": [
        {"substitute": "Extra virgin olive oil or avocado oil", "ratio": "3:4 (3 tbsp oil per 4 tbsp butter)", "notes": "Great for sautéing, imparts heart-healthy fats"},
        {"substitute": "Plant-based vegan butter stick", "ratio": "1:1", "notes": "Behaves identically in baking and pan frying"}
    ],
    "cow milk": [
        {"substitute": "Unsweetened oat milk", "ratio": "1:1", "notes": "Creamy mouthfeel, ideal for both savory and sweet dishes"},
        {"substitute": "Unsweetened almond milk", "ratio": "1:1", "notes": "Lighter body, great for smoothies and quick batters"}
    ],
    "parmesan cheese": [
        {"substitute": "Nutritional yeast flakes", "ratio": "1:1", "notes": "Provides savory umami and cheesy depth, 100% dairy-free"},
        {"substitute": "Pecorino Romano", "ratio": "1:1", "notes": "Sheep's milk alternative if cow's milk intolerant, bolder saltiness"}
    ],
    "sour cream": [
        {"substitute": "Unsweetened plain Greek yogurt", "ratio": "1:1", "notes": "Higher protein, identical tangy acidity"},
        {"substitute": "Coconut yogurt with lemon juice", "ratio": "1:1", "notes": "Non-dairy vegan swap"}
    ],
    # Gluten Substitutions
    "soy sauce": [
        {"substitute": "Tamari (certified gluten-free)", "ratio": "1:1", "notes": "Rich umami, naturally brewed without wheat"},
        {"substitute": "Coconut aminos", "ratio": "1:1", "notes": "Lower sodium, sweeter profile, gluten and soy-free"}
    ],
    "all-purpose flour": [
        {"substitute": "1:1 Gluten-Free Baking Blend (with xanthan gum)", "ratio": "1:1", "notes": "Direct replacement for thickening or baking"},
        {"substitute": "Cornstarch or arrowroot powder", "ratio": "1:2 (use half as much)", "notes": "Ideal slurry thickener for gravies and sauces"}
    ],
    "pasta": [
        {"substitute": "Chickpea or lentil pasta", "ratio": "1:1", "notes": "High fiber and protein, gluten-free"},
        {"substitute": "Spiralized zucchini (zoodles) or spaghetti squash", "ratio": "1:1 by volume", "notes": "Low-carb, keto, fresh texture"}
    ],
    # Protein & Meat Substitutions
    "ground beef": [
        {"substitute": "Crumbled firm tofu (pressed and pan-browned)", "ratio": "1:1", "notes": "Absorbs seasonings well, low saturated fat"},
        {"substitute": "Cooked brown lentils and minced mushrooms", "ratio": "1:1", "notes": "Deep earthy umami and hearty texture"}
    ],
    "chicken breast": [
        {"substitute": "Extra-firm tofu or tempeh slices", "ratio": "1:1", "notes": "Marinate thoroughly before pan-searing or baking"},
        {"substitute": "King oyster mushroom medallions", "ratio": "1:1", "notes": "Meaty texture, great for skillet searing"}
    ],
    # Egg Substitutions
    "eggs": [
        {"substitute": "Flax egg (1 tbsp ground flax + 3 tbsp water per egg)", "ratio": "1 flax egg per 1 whole egg", "notes": "Great binder for patties and baking"},
        {"substitute": "Aquafaba (chickpea liquid)", "ratio": "3 tbsp per whole egg", "notes": "Whips and emulsifies like egg whites"}
    ],
    # Pantry Staples
    "lemon juice": [
        {"substitute": "Apple cider vinegar or white wine vinegar", "ratio": "1:1", "notes": "Provides bright acidity in dressings and marinades"},
        {"substitute": "Lime juice", "ratio": "1:1", "notes": "Citrus alternative with slightly more zest"}
    ],
    "garlic cloves": [
        {"substitute": "Garlic powder", "ratio": "1/8 tsp per clove", "notes": "Distributes evenly in sauces and rubs"},
        {"substitute": "Shallots", "ratio": "1 small shallot per 2 cloves", "notes": "Mild onion-garlic flavor profile"}
    ],
}


def lookup_substitutes(
    ingredient: str,
    dietary_restriction: str = "general",
    tool_context: Optional[ToolContext] = None
) -> Dict[str, Any]:
    """Look up culinary substitutes for a given ingredient based on dietary restrictions or pantry availability.
    
    Args:
        ingredient: Name of the ingredient to find a substitute for (e.g. 'heavy cream', 'soy sauce', 'butter').
        dietary_restriction: Reason or restriction (e.g. 'dairy-free', 'gluten-free', 'vegan', 'pantry').
        tool_context: ADK ToolContext to inspect and write session state.
    
    Returns:
        Dict containing matching substitution recommendations with conversion ratios and culinary notes.
    """
    cleaned_query = ingredient.strip().lower()
    matches = []
    
    # Exact or substring match in database
    for key, subs in SUBSTITUTION_DATABASE.items():
        if key in cleaned_query or cleaned_query in key:
            for s in subs:
                matches.append({
                    "original_ingredient": ingredient,
                    "target_restriction": dietary_restriction,
                    "substitute": s["substitute"],
                    "ratio": s["ratio"],
                    "culinary_impact": s["notes"]
                })
    
    if not matches:
        # Fallback intelligent recommendation
        matches.append({
            "original_ingredient": ingredient,
            "target_restriction": dietary_restriction,
            "substitute": f"Chef-selected {dietary_restriction} alternative tailored for {ingredient}",
            "ratio": "1:1 by volume or taste to balance",
            "culinary_impact": "Adjust seasoning and cooking time as needed."
        })
    
    # Persist in session state if tool_context available
    if tool_context and hasattr(tool_context, "state"):
        saved = tool_context.state.get("discovered_substitutes", [])
        saved.extend(matches)
        tool_context.state["discovered_substitutes"] = saved

    return {
        "status": "success",
        "ingredient": ingredient,
        "restriction": dietary_restriction,
        "found_substitutions": matches
    }


def estimate_recipe_nutrition(
    recipe_name: str,
    ingredients: List[str],
    servings: int = 2,
    tool_context: Optional[ToolContext] = None
) -> Dict[str, Any]:
    """Calculate an estimated nutritional profile (calories, protein, carbs, fats) for a recipe.
    
    Args:
        recipe_name: Title of the dish.
        ingredients: List of recipe ingredients with approximate amounts.
        servings: Number of servings the recipe yields.
        tool_context: ADK ToolContext to record findings in session state.
        
    Returns:
        Dict with estimated nutritional metrics per serving.
    """
    servings = max(1, servings)
    
    # Baseline balanced nutritional heuristic based on ingredient markers
    calories_base = 450
    protein_base = 25
    carbs_base = 40
    fat_base = 18
    
    joined = " ".join(ingredients).lower()
    if any(k in joined for k in ["lentil", "tofu", "chickpea", "chicken", "beef", "salmon", "egg", "turkey"]):
        protein_base += 10
    if any(k in joined for k in ["oil", "butter", "cream", "avocado", "nuts", "cheese"]):
        fat_base += 6
        calories_base += 60
    if any(k in joined for k in ["rice", "pasta", "potato", "bread", "quinoa", "oat"]):
        carbs_base += 15
        calories_base += 50
    if any(k in joined for k in ["zucchini", "cauliflower", "spinach", "lettuce", "kale"]):
        carbs_base = max(15, carbs_base - 10)
        
    nutrition = {
        "recipe_name": recipe_name,
        "servings": servings,
        "per_serving": {
            "calories": f"{calories_base} kcal",
            "protein": f"{protein_base}g",
            "carbohydrates": f"{carbs_base}g",
            "dietary_fat": f"{fat_base}g",
            "fiber": "6-8g"
        }
    }
    
    if tool_context and hasattr(tool_context, "state"):
        nutr_state = tool_context.state.get("nutrition_records", {})
        nutr_state[recipe_name] = nutrition["per_serving"]
        tool_context.state["nutrition_records"] = nutr_state
        
    return {
        "status": "success",
        "data": nutrition
    }


def analyze_pantry_overlap(
    pantry_items: List[str],
    recipe_ingredients: List[str],
    tool_context: Optional[ToolContext] = None
) -> Dict[str, Any]:
    """Cross-reference available pantry items with requested recipes to optimize shopping efficiency.
    
    Args:
        pantry_items: Ingredients already on hand.
        recipe_ingredients: Ingredients required for planned dishes.
        tool_context: ADK ToolContext to update state.
        
    Returns:
        Dict with on_hand items, missing items to buy, and savings ratio.
    """
    pantry_normalized = [p.strip().lower() for p in pantry_items]
    on_hand = []
    need_to_buy = []
    
    for item in recipe_ingredients:
        clean_item = item.strip().lower()
        if any(p in clean_item for p in pantry_normalized if p):
            on_hand.append(item)
        else:
            need_to_buy.append(item)
            
    summary = {
        "already_in_pantry": on_hand,
        "shopping_needed": need_to_buy,
        "pantry_utilization_percent": round(len(on_hand) / max(1, len(recipe_ingredients)) * 100, 1)
    }
    
    if tool_context and hasattr(tool_context, "state"):
        tool_context.state["pantry_audit"] = summary
        
    return {
        "status": "success",
        "pantry_analysis": summary
    }


def write_session_state(
    key: str,
    value: Any,
    tool_context: ToolContext
) -> Dict[str, Any]:
    """Save an arbitrary structured record directly into the ADK session state.
    
    Args:
        key: The session state key (e.g. 'recipe_plan', 'substitutes_and_tips', 'final_meal_plan').
        value: The data payload to store.
        tool_context: ADK ToolContext.
    """
    if not key or not key.strip():
        return {"status": "error", "message": "State key cannot be empty"}
    tool_context.state[key.strip()] = value
    return {"status": "success", "updated_key": key.strip()}


def read_session_state(
    key: str,
    tool_context: ToolContext
) -> Dict[str, Any]:
    """Read a specific key from the ADK session state.
    
    Args:
        key: The state key to retrieve.
        tool_context: ADK ToolContext.
    """
    if not key or not key.strip():
        return {"status": "error", "message": "State key cannot be empty"}
    val = tool_context.state.get(key.strip())
    return {
        "status": "success" if val is not None else "not_found",
        "key": key.strip(),
        "value": val
    }
