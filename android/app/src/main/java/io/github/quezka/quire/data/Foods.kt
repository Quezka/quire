package io.github.quezka.quire.data

import io.github.quezka.quire.domain.Food
import io.github.quezka.quire.domain.Macros
import io.github.quezka.quire.sync.Settings
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder

/** foods used on this phone (not synced = desktop `foods` table): newest first, favourites on top, max 200 */
class FoodStore(private val settings: Settings) {
    private val key = "meals.foods"

    fun all(): List<Food> = runCatching {
        Json.parseToJsonElement(settings.get(key) ?: "[]").jsonArray.mapNotNull { decode(it.jsonObject) }
    }.getOrDefault(emptyList())

    fun matching(text: String): List<Food> {
        val q = text.trim().lowercase()
        return all().filter { q.isEmpty() || q in it.label().lowercase() }.sortedByDescending { it.favourite }
    }

    /** used now -> front ; same barcode | same name+brand = same food */
    fun keep(food: Food) {
        val rest = all().filterNot { same(it, food) }
        val old = all().firstOrNull { same(it, food) }
        save(listOf(food.copy(favourite = old?.favourite ?: food.favourite)) + rest)
    }

    fun setFavourite(food: Food, on: Boolean) = save(all().map { if (same(it, food)) it.copy(favourite = on) else it })
    fun forget(food: Food) = save(all().filterNot { same(it, food) })

    private fun same(a: Food, b: Food) = if (a.barcode.isNotEmpty() && b.barcode.isNotEmpty()) a.barcode == b.barcode
        else a.name.equals(b.name, true) && a.brand.equals(b.brand, true)

    private fun save(foods: List<Food>) = settings.set(key, JsonArray(foods.take(200).map(::encode)).toString())

    private fun encode(f: Food) = JsonObject(mapOf("name" to JsonPrimitive(f.name), "brand" to JsonPrimitive(f.brand),
        "barcode" to JsonPrimitive(f.barcode), "kcal" to JsonPrimitive(f.per100g.kcal), "protein" to JsonPrimitive(f.per100g.protein),
        "carbs" to JsonPrimitive(f.per100g.carbs), "fat" to JsonPrimitive(f.per100g.fat),
        "serving" to JsonPrimitive(f.servingG), "fav" to JsonPrimitive(f.favourite)))

    private fun decode(o: JsonObject): Food? {
        fun d(k: String) = (o[k] as? JsonPrimitive)?.doubleOrNull
        fun s(k: String) = (o[k] as? JsonPrimitive)?.contentOrNull.orEmpty()
        val name = s("name").ifBlank { return null }
        return Food(name, s("brand"), s("barcode"), Macros(d("kcal") ?: 0.0, d("protein") ?: 0.0, d("carbs") ?: 0.0, d("fat") ?: 0.0),
            d("serving"), s("fav") == "true")
    }
}

/** open food facts (no key, read only) = desktop infrastructure/openfoodfacts.rs ; call off the main thread */
class OpenFoodFacts(private val version: String, private val base: String = "https://world.openfoodfacts.org") {
    private val fields = "code,product_name,product_name_it,product_name_en,brands,nutriments,serving_quantity"

    fun search(text: String): List<Food> {
        val q = URLEncoder.encode(text.trim(), "UTF-8")
        val v = get("$base/cgi/search.pl?search_terms=$q&search_simple=1&action=process&json=1&page_size=24&fields=$fields")
        return (v["products"] as? JsonArray)?.mapNotNull { (it as? JsonObject)?.let(::parse) }.orEmpty()
    }

    fun barcode(code: String): Food? {
        val digits = code.filter(Char::isDigit).ifEmpty { return null }
        val v = get("$base/api/v2/product/$digits?fields=$fields")
        return (v["product"] as? JsonObject)?.let(::parse)
    }

    private fun get(url: String): JsonObject {
        val c = URL(url).openConnection() as HttpURLConnection
        c.connectTimeout = 10_000; c.readTimeout = 15_000
        c.setRequestProperty("User-Agent", "Quire/$version (android)")
        try {
            if (c.responseCode != 200) error("HTTP ${c.responseCode}")
            return Json.parseToJsonElement(c.inputStream.bufferedReader().readText()).jsonObject
        } finally { c.disconnect() }
    }

    companion object {
        fun parse(p: JsonObject): Food? {
            fun s(k: String) = (p[k] as? JsonPrimitive)?.contentOrNull?.trim()?.takeIf { it.isNotEmpty() }
            val name = s("product_name_it") ?: s("product_name") ?: s("product_name_en") ?: return null
            val n = p["nutriments"] as? JsonObject ?: return null
            fun num(o: JsonObject, k: String) = (o[k] as? JsonPrimitive)?.let { it.doubleOrNull ?: it.contentOrNull?.toDoubleOrNull() }
            val kcal = num(n, "energy-kcal_100g") ?: num(n, "energy_100g")?.let { it / 4.184 } ?: return null
            val brand = s("brands")?.split(',')?.first()?.trim().orEmpty()
            return Food(name, brand, s("code").orEmpty(),
                Macros(kcal, num(n, "proteins_100g") ?: 0.0, num(n, "carbohydrates_100g") ?: 0.0, num(n, "fat_100g") ?: 0.0).rounded(),
                num(p, "serving_quantity")?.takeIf { it > 0 && it < 2000 })
        }
    }
}
