"""Meal planning and prep: what you'll eat when, what to cook ahead, and what to buy (synced like ideas)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from .errors import ValidationError

SLOTS = ("breakfast", "lunch", "dinner", "snack")


@dataclass(frozen=True)
class Meal:
    day: date
    slot: str
    title: str
    ingredients: str = ""  # one per line ("- " allowed), for the shopping list
    prep_day: date | None = None  # cooked ahead on this day (meal prep)
    id: int | None = None

    def validate(self) -> None:
        if not self.title.strip():
            raise ValidationError("Give the meal a name.")
        if self.slot not in SLOTS:
            raise ValidationError("Pick breakfast, lunch, dinner or a snack.")
        if self.prep_day is not None and self.prep_day > self.day:
            raise ValidationError("Prep it before the day you eat it.")


def ingredient_lines(text: str) -> list[str]:
    out = []
    for line in text.splitlines():
        item = line.strip().lstrip("-*•").strip()
        if item:
            out.append(item)
    return out


def shopping_list(meals: list[Meal]) -> list[tuple[str, int]]:
    """Every ingredient of these meals once (case ignored, first spelling kept), with how many meals need it,
    in the order they first come up (day, then slot)."""
    order = sorted(meals, key=lambda m: (m.day, SLOTS.index(m.slot) if m.slot in SLOTS else 9))
    seen: dict[str, list] = {}
    for meal in order:
        for item in ingredient_lines(meal.ingredients):
            key = " ".join(item.lower().split())
            if key in seen:
                seen[key][1] += 1
            else:
                seen[key] = [item, 1]
    return [(name, count) for name, count in seen.values()]
