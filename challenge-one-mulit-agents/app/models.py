"""Data models for Meal Planning Multi-Agent System in recipe-agent."""

from typing import List, Dict, Optional, Any
from pydantic import AliasChoices, BaseModel, Field


class MealPlanRequest(BaseModel):
    """User input request for meal planning."""
    raw_query: str = Field(..., description="The user's raw prompt or meal planning request")
    dietary_preferences: List[str] = Field(default_factory=list, description="Dietary preferences (e.g. vegan, keto, Mediterranean)")
    allergies_or_restrictions: List[str] = Field(default_factory=list, description="Allergies or exclusions (e.g. nuts, dairy, gluten)")
    target_servings: int = Field(default=2, description="Number of servings per meal")
    target_days: int = Field(default=3, description="Number of days or meals to plan")
    time_limit_minutes: Optional[int] = Field(default=45, description="Max preparation/cooking time in minutes per meal")
    available_pantry: List[str] = Field(default_factory=list, description="Ingredients already available at home")


class ResearchInsights(BaseModel):
    """Culinary research synthesized from the user's request."""
    detected_cuisine: str = Field(..., description="Target cuisine style or fusion profile")
    dietary_tags: List[str] = Field(default_factory=list, description="Detected dietary classifications")
    nutritional_focus: str = Field(..., description="Nutritional emphasis (e.g. high-protein, heart-healthy, low-sodium)")
    time_and_skill_feasibility: str = Field(..., description="Assessment of complexity vs available prep time")
    pantry_opportunities: List[str] = Field(default_factory=list, description="Identified pantry items that can be utilized")
    key_culinary_themes: List[str] = Field(default_factory=list, description="Core flavor profiles and cooking techniques")
    notes: str = Field(default="", description="Research observations and context")


class ValidationResult(BaseModel):
    """Safety, nutritional, and culinary constraint validation."""
    is_valid: bool = Field(..., description="Whether the request is culinary and safely actionable")
    allergen_safety_check: str = Field(..., description="Allergen check outcome and cross-reactivity warnings")
    dietary_consistency_check: str = Field(..., description="Checks for conflicting dietary requirements")
    feasibility_status: str = Field(..., description="Realistic preparation and ingredient availability status")
    warnings: List[str] = Field(default_factory=list, description="Identified warnings or caution flags")
    recommendations: List[str] = Field(default_factory=list, description="Suggested modifications or safeguards")


class RefinedMealRequest(BaseModel):
    """Refined and structured specification for downstream agents."""
    goal_statement: str = Field(..., description="Refined, actionable meal planning goal")
    cuisine_profile: str = Field(..., description="Target culinary theme and flavor direction")
    approved_dietary_rules: List[str] = Field(default_factory=list, description="Validated dietary rules to strictly obey")
    excluded_ingredients: List[str] = Field(default_factory=list, description="Hard-banned ingredients (allergens, dislikes)")
    servings: int = Field(default=2, description="Target portions")
    meals_count: int = Field(default=3, description="Number of distinct meals planned")
    prep_budget_minutes: int = Field(default=45, description="Maximum cooking minutes per meal")
    chef_guidance: str = Field(default="", description="Guiding culinary instructions for the recipe developer")


class RecipeItem(BaseModel):
    """Individual recipe item."""
    meal_slot: str = Field(default="Meal", description="e.g. 'Day 1 Dinner', 'Quick Weeknight Lunch'")
    title: str = Field(default="Curated Dish", description="Name of the dish")
    description: str = Field(default="", description="Flavor and texture description")
    prep_time_minutes: int = Field(default=15, description="Prep time in minutes")
    cook_time_minutes: int = Field(default=20, description="Cook time in minutes")
    servings: int = Field(default=2, description="Number of servings")
    ingredients: List[str] = Field(default_factory=list, description="List of measured ingredients")
    instructions: List[str] = Field(default_factory=list, description="Step-by-step cooking instructions")
    nutrition_highlights: Dict[str, str] = Field(
        default_factory=dict,
        description="Key nutrition metrics (e.g. Calories, Protein, Carbs, Fat)"
    )


class RecipePlan(BaseModel):
    """Recipe developer agent's output."""
    recipes: List[RecipeItem] = Field(default_factory=list, description="Curated recipes")
    prep_order_strategy: str = Field(default="", description="Recommended batch-prep and cooking sequence")
    total_prep_efficiency_score: str = Field(default="", description="Evaluation of kitchen efficiency")


class SubstitutionItem(BaseModel):
    """Ingredient substitution recommendation."""
    original_ingredient: str = Field(default="Ingredient", description="Ingredient being replaced")
    substitute: str = Field(default="Alternative", description="Recommended alternative ingredient")
    ratio: str = Field(default="1:1", description="Substitution conversion ratio (e.g. 1:1, use half amount)")
    dietary_benefit: str = Field(default="", description="Why this substitution is recommended (e.g. dairy-free, pantry swap)")
    culinary_note: str = Field(default="", description="Impact on flavor, texture, or cooking temperature")


class KitchenAssistantReport(BaseModel):
    """Kitchen Assistant agent's output."""
    substitutions: List[SubstitutionItem] = Field(default_factory=list, description="List of ingredient substitutes")
    pantry_efficiency_tips: List[str] = Field(default_factory=list, description="Tips for utilizing existing pantry staples")
    food_waste_prevention: List[str] = Field(default_factory=list, description="Methods to repurpose scraps and leftovers")
    batch_prep_hacks: List[str] = Field(default_factory=list, description="Time-saving kitchen techniques")


class CompleteMealPlan(BaseModel):
    """Head Chef's finalized synthesized meal plan."""
    plan_title: str = Field(default="Customized Meal Plan", description="Title of the customized meal plan")
    chef_overview: str = Field(default="Curated chef meal plan tailored to your preferences.", description="Head Chef's introduction and menu narrative")
    recipes: List[RecipeItem] = Field(default_factory=list, description="Detailed recipe roster")
    substitutions_matrix: List[SubstitutionItem] = Field(default_factory=list, description="Practical substitutions table")
    consolidated_grocery_list: Dict[str, List[str]] = Field(
        default_factory=dict,
        description="Categorized grocery list (e.g. Produce, Pantry, Protein, Spices)"
    )
    culinary_timeline: List[str] = Field(default_factory=list, description="Day-by-day or prep-ahead schedule")
    kitchen_hacks: List[str] = Field(default_factory=list, description="Chef's secrets and kitchen tips")
    closing_notes: str = Field(default="", description="Final advice from the Head Chef")


class HumanFeedback(BaseModel):
    """Human-in-the-loop adequacy evaluation."""
    is_adequate: bool = Field(
        default=True,
        validation_alias=AliasChoices("is_adequate", "is_adequete"),
        description="Whether the user finds the plan adequate",
    )
    user_feedback: str = Field(
        default="",
        validation_alias=AliasChoices("user_feedback", "feedback"),
        description="Feedback or adjustment notes from the user",
    )
    refinement_actions_taken: List[str] = Field(
        default_factory=list,
        description="Actions taken to satisfy user feedback",
    )
