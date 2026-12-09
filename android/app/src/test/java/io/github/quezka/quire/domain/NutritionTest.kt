package io.github.quezka.quire.domain

import io.github.quezka.quire.data.OpenFoodFacts
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/** same numbers as desktop `crates/quire/src/domain/meals.rs` tests */
class NutritionTest {
    @Test fun goalFromBody() {
        val b = Body(60.0, 165.0, 25, false, 1.375, Aim.KEEP)
        assertEquals(1850.0, b.dailyKcal(), 0.0)
        val g = b.goal()
        assertEquals(72.0, g.protein, 0.0)
        assertEquals(62.0, g.fat, 0.0)
        assertEquals(1200.0, Body(40.0, 150.0, 60, false, 1.2, Aim.LOSE).dailyKcal(), 0.0)
    }

    @Test fun gramsAndTotals() {
        val m = Macros(250.0, 10.0, 30.0, 8.0).forGrams(50.0)
        assertEquals(125.0, m.kcal, 0.0)
        val day = LocalDateDay
        val t = Nutrition.totals(listOf(Meal("a", day, "lunch", "x", kcal = 500.0, protein = 20.0, carbs = 60.0, fat = 10.0),
            Meal("b", day, "dinner", "y"), Meal("c", day, "snack", "z", kcal = 100.0, protein = 1.0, carbs = 2.0, fat = 3.0)))
        assertEquals(Macros(600.0, 21.0, 62.0, 13.0), t)
    }

    @Test fun openFoodFactsProduct() {
        val p = Json.parseToJsonElement("""{"code":"8001","product_name_it":"Biscotti","brands":"Forno, Altro",
            "nutriments":{"energy_100g":1883,"proteins_100g":"7.2","carbohydrates_100g":70,"fat_100g":17.5},"serving_quantity":25}""").jsonObject
        val f = OpenFoodFacts.parse(p)!!
        assertEquals("Biscotti · Forno", f.label())
        assertEquals(450.0, f.per100g.kcal, 0.0)
        assertEquals(7.2, f.per100g.protein, 0.0)
        assertEquals(25.0, f.servingG!!, 0.0)
        assertNull(OpenFoodFacts.parse(Json.parseToJsonElement("""{"product_name":"x"}""").jsonObject))
    }

    private val LocalDateDay = java.time.LocalDate.of(2026, 12, 9)
}
