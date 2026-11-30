from __future__ import annotations

from datetime import date, timedelta

from ...domain.errors import NotFound
from ...domain.meals import SLOTS, Meal, shopping_list
from ..bus import ChangeBus, Topic
from ..inputs import MealInput
from ..ports import Clock, MealRepository
from ..records import MealRecord


def week_start(day: date) -> date:
    return day - timedelta(days=day.weekday())


class MealService:
    """Meals by day and slot, the week's shopping list, and what to cook ahead (prep) on a given day."""

    SLOTS = SLOTS

    def __init__(self, repo: MealRepository, clock: Clock, bus: ChangeBus):
        self._repo, self._clock, self._bus = repo, clock, bus

    def week(self, start: date) -> list[MealRecord]:
        return [_record(m) for m in self._repo.between(start, start + timedelta(days=6))]

    def on(self, day: date) -> list[MealRecord]:
        return [_record(m) for m in self._repo.between(day, day)]

    def prep_on(self, day: date) -> list[MealRecord]:
        """Meals to cook ahead today (their prep day), soonest eaten first."""
        return [_record(m) for m in self._repo.prep_between(day, day)]

    def shopping(self, start: date) -> list[tuple[str, int]]:
        return shopping_list(self._repo.between(start, start + timedelta(days=6)))

    def meal(self, meal_id: int) -> MealRecord:
        m = self._repo.get(meal_id)
        if m is None:
            raise NotFound("That meal is gone.")
        return _record(m)

    def save(self, meal_id: int | None, data: MealInput) -> int:
        meal = Meal(data.day, data.slot, data.title.strip(), data.ingredients.strip(), data.prep_day, meal_id)
        meal.validate()
        if meal_id is None:
            meal_id = self._repo.add(meal)
        else:
            self._repo.update(meal)
        self._bus.publish(Topic.MEALS)
        return meal_id

    def copy_week(self, source: date, target: date) -> int:
        """Plan next week like this one: every meal of the week starting `source` again 7*n days later."""
        shift = target - source
        meals = self._repo.between(source, source + timedelta(days=6))
        for m in meals:
            self._repo.add(Meal(m.day + shift, m.slot, m.title, m.ingredients,
                                m.prep_day + shift if m.prep_day else None))
        if meals:
            self._bus.publish(Topic.MEALS)
        return len(meals)

    def delete(self, meal_id: int) -> None:
        self._repo.delete(meal_id)
        self._bus.publish(Topic.MEALS)


def _record(m: Meal) -> MealRecord:
    return MealRecord(m.id, m.day, m.slot, m.title, m.ingredients, m.prep_day)
