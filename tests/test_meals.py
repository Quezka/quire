from datetime import timedelta

import pytest

from quire.application.inputs import MealInput
from quire.domain.errors import ValidationError
from quire.domain.meals import Meal, shopping_list


def test_shopping_list_merges_and_counts():
    d = __import__("datetime").date(2026, 12, 1)
    meals = [Meal(d, "dinner", "Pasta", "- Pasta\n- tomatoes\n"), Meal(d, "lunch", "Salad", "Tomatoes\nfeta"),
             Meal(d + timedelta(days=1), "breakfast", "Eggs", "eggs")]
    assert shopping_list(meals) == [("Tomatoes", 2), ("feta", 1), ("Pasta", 1), ("eggs", 1)]  # lunch before dinner


def test_meals_week_prep_and_copy(services, clock):
    from quire.application.services.meals import week_start
    start = week_start(clock.today())
    sunday = start - timedelta(days=1)
    meal_id = services.meals.save(None, MealInput(start + timedelta(days=2), "dinner", "Chili", "beans\nrice", sunday))
    services.meals.save(None, MealInput(start, "lunch", "Soup", "carrots"))
    with pytest.raises(ValidationError):
        services.meals.save(None, MealInput(start, "lunch", "  "))
    with pytest.raises(ValidationError):
        services.meals.save(None, MealInput(start, "dinner", "Late", prep_day=start + timedelta(days=1)))
    assert [m.title for m in services.meals.week(start)] == ["Soup", "Chili"]
    assert [m.id for m in services.meals.prep_on(sunday)] == [meal_id]
    assert [x for x, _n in services.meals.shopping(start)] == ["carrots", "beans", "rice"]
    assert services.meals.copy_week(start, start + timedelta(days=7)) == 2
    assert {m.title for m in services.meals.week(start + timedelta(days=7))} == {"Soup", "Chili"}


