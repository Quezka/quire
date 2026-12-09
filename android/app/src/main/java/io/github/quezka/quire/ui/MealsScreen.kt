package io.github.quezka.quire.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowLeft
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.ShoppingCart
import androidx.compose.material3.Button
import androidx.compose.material3.Checkbox
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import io.github.quezka.quire.Container
import io.github.quezka.quire.R
import io.github.quezka.quire.domain.Meal
import io.github.quezka.quire.domain.Meals
import io.github.quezka.quire.domain.Macros
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.horizontalScroll
import androidx.compose.material.icons.filled.QrCodeScanner
import androidx.compose.material.icons.filled.Star
import androidx.compose.material.icons.outlined.StarBorder
import kotlinx.coroutines.launch
import io.github.quezka.quire.domain.Nutrition
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material.icons.filled.Search
import java.time.LocalDate
import java.time.format.TextStyle
import java.util.Locale

private fun slotName(slot: String) = when (slot) {
    "breakfast" -> R.string.meal_breakfast
    "lunch" -> R.string.meal_lunch
    "snack" -> R.string.meal_snack
    else -> R.string.meal_dinner
}

private fun dayName(d: LocalDate) = d.dayOfWeek.getDisplayName(TextStyle.SHORT, Locale.getDefault()) + " " + d.dayOfMonth

/** Meals: the week by day (tap a meal to edit, + to add), meal prep, shopping list (ticks kept on this phone). */
@Composable
fun MealsScreen(container: Container, version: Int, back: () -> Unit) {
    val repo = container.repository
    val settings = container.settings
    var start by remember { mutableStateOf(Meals.weekStart(repo.today())) }
    var local by remember { mutableIntStateOf(0) }
    val week = remember(version, local, start) { repo.mealsBetween(start, start.plusDays(6)) }
    var editing by remember { mutableStateOf<Meal?>(null) }
    var shopping by remember { mutableStateOf(false) }
    var goalEditing by remember { mutableStateOf(false) }

    Scaffold(containerColor = MaterialTheme.colorScheme.background) { pad ->
        Column(Modifier.fillMaxSize().padding(pad).imePadding()) {
            PageBar(stringResource(if (shopping) R.string.meal_shopping else if (goalEditing) R.string.meal_goal else R.string.nav_meals),
                { when { editing != null -> editing = null; shopping -> shopping = false; goalEditing -> goalEditing = false; else -> back() } }) {
                if (editing == null && !shopping && !goalEditing) IconButton(onClick = { shopping = true }) {
                    Icon(Icons.Filled.ShoppingCart, stringResource(R.string.meal_shopping))
                }
            }
            val e = editing
            when {
                e != null -> MealEditor(e, settings, { m -> repo.saveMeal(m); editing = null; local++ },
                    delete = if (e.uid.isEmpty()) null else ({ repo.deleteMeal(e.uid); editing = null; local++ })) { editing = null }
                goalEditing -> GoalEditor(settings) { goalEditing = false; local++ }
                shopping -> Shopping(week, settings, start)
                else -> {
                    Row(Modifier.fillMaxWidth().padding(horizontal = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                        IconButton(onClick = { start = start.minusDays(7) }) { Icon(Icons.AutoMirrored.Filled.KeyboardArrowLeft, null) }
                        Text("${dayName(start)} – ${dayName(start.plusDays(6))}", Modifier.weight(1f),
                            style = MaterialTheme.typography.titleMedium)
                        IconButton(onClick = { start = start.plusDays(7) }) { Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, null) }
                    }
                    LazyColumn(Modifier.fillMaxSize(), contentPadding = androidx.compose.foundation.layout.PaddingValues(bottom = 32.dp)) {
                        item {
                            val today = repo.today()
                            val eaten = Nutrition.totals(week.filter { it.day == today })
                            TodayNutrition(eaten, readGoal(settings), shownDay = if (today in start..start.plusDays(6)) today else null) { goalEditing = true }
                        }
                        val prep = week.filter { it.prepDay != null }.sortedBy { it.prepDay }
                        if (prep.isNotEmpty()) item {
                            Column(Modifier.padding(16.dp, 8.dp)) {
                                Text(stringResource(R.string.meal_prep_week), fontWeight = FontWeight.Bold)
                                for (m in prep) Text("• ${dayName(m.prepDay!!)}: ${m.title} (${dayName(m.day)})",
                                    color = MaterialTheme.colorScheme.onSurfaceVariant)
                            }
                        }
                        items((0L..6L).map { start.plusDays(it) }) { day ->
                            Column(Modifier.fillMaxWidth().padding(16.dp, 8.dp)) {
                                val dayKcal = week.filter { it.day == day }.sumOf { it.kcal ?: 0.0 }
                                Text(dayName(day) + if (dayKcal > 0) "  ·  ${dayKcal.toInt()} kcal" else "", fontWeight = FontWeight.Bold,
                                    color = if (day == repo.today()) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurface)
                                for (slot in Meals.SLOTS) {
                                    val here = week.filter { it.day == day && it.slot == slot }
                                    Row(verticalAlignment = Alignment.CenterVertically) {
                                        Text(stringResource(slotName(slot)), Modifier.padding(end = 8.dp).fillMaxWidth(0.28f),
                                            color = MaterialTheme.colorScheme.onSurfaceVariant)
                                        Row(Modifier.weight(1f), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                                            for (m in here) FilterChip(false, { editing = m }, { Text(m.title + (m.kcal?.let { " · ${it.toInt()}" } ?: "")) })
                                        }
                                        IconButton(onClick = { editing = Meal("", day, slot, "", "", null) }) {
                                            Icon(Icons.Filled.Add, stringResource(R.string.meal_add))
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun Shopping(week: List<Meal>, settings: io.github.quezka.quire.sync.Settings, start: LocalDate) {
    val key = "meals.bought.$start"
    var bought by remember(start) { mutableStateOf(settings.get(key).orEmpty().split("\n").filter { it.isNotEmpty() }.toSet()) }
    val list = remember(week) { Meals.shoppingList(week) }
    if (list.isEmpty()) Text(stringResource(R.string.meal_shopping_empty), Modifier.padding(16.dp), color = MaterialTheme.colorScheme.onSurfaceVariant)
    LazyColumn(Modifier.fillMaxSize()) {
        items(list, key = { it.first }) { (item, count) ->
            Row(Modifier.fillMaxWidth().clickable {
                bought = if (item in bought) bought - item else bought + item
                settings.set(key, bought.joinToString("\n")) // ticks: this phone only
            }.padding(8.dp, 0.dp), verticalAlignment = Alignment.CenterVertically) {
                Checkbox(item in bought, null)
                Text(item + if (count > 1) "  ×$count" else "")
            }
        }
    }
}

@Composable
private fun MealEditor(start: Meal, settings: io.github.quezka.quire.sync.Settings, save: (Meal) -> Unit, delete: (() -> Unit)?, cancel: () -> Unit) {
    var finding by remember { mutableStateOf(false) }
    var title by remember { mutableStateOf(start.title) }
    var slot by remember { mutableStateOf(start.slot) }
    var ingredients by remember { mutableStateOf(start.ingredients) }
    var prep by remember { mutableStateOf(start.prepDay != null) }
    var prepBefore by remember { mutableIntStateOf(start.prepDay?.let { (start.day.toEpochDay() - it.toEpochDay()).toInt() } ?: 1) }
    fun shown(v: Double?) = v?.let { if (it % 1.0 == 0.0) it.toInt().toString() else "%.1f".format(it) } ?: ""
    var numbers by remember { mutableStateOf(listOf(start.kcal, start.protein, start.carbs, start.fat).map(::shown)) }
    fun parsed(i: Int) = numbers[i].trim().replace(',', '.').toDoubleOrNull()
    val counted = numbers.any { it.isNotBlank() }
    val numbersOk = !counted || (parsed(0) != null && (0..3).all { numbers[it].isBlank() || (parsed(it) ?: -1.0) >= 0.0 })
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Text(dayName(start.day), style = MaterialTheme.typography.titleMedium)
        OutlinedTextField(title, { title = it }, Modifier.fillMaxWidth(), label = { Text(stringResource(R.string.meal_name)) }, singleLine = true)
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            for (s in Meals.SLOTS) FilterChip(slot == s, { slot = s }, { Text(stringResource(slotName(s))) })
        }
        OutlinedTextField(ingredients, { ingredients = it }, Modifier.fillMaxWidth().height(140.dp),
            label = { Text(stringResource(R.string.meal_ingredients)) })
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(stringResource(R.string.meal_nutrition), Modifier.weight(1f), style = MaterialTheme.typography.titleSmall)
            FilledTonalButton(onClick = { finding = !finding }) {
                Icon(Icons.Filled.Search, null); Text("  " + stringResource(R.string.meal_add_food))
            }
        }
        if (finding) FoodFinder(settings) { food, grams ->
            val add = food.per100g.forGrams(grams)
            val now = (0..3).map { parsed(it) ?: 0.0 }
            val sum = Macros(now[0], now[1], now[2], now[3]) + add
            numbers = listOf(sum.kcal, sum.protein, sum.carbs, sum.fat).map { shown(Math.round(it * 10) / 10.0) }
            ingredients = (ingredients.trimEnd() + "\n" + "${food.name} — ${shown(grams)} g").trim()
            if (title.isBlank()) title = food.name
            finding = false
        }
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            for ((i, label) in listOf(R.string.meal_kcal, R.string.meal_protein, R.string.meal_carbs, R.string.meal_fat).withIndex()) {
                OutlinedTextField(numbers[i], { v -> numbers = numbers.toMutableList().also { it[i] = v } }, Modifier.weight(1f),
                    label = { Text(stringResource(label), maxLines = 1) }, singleLine = true,
                    keyboardOptions = androidx.compose.foundation.text.KeyboardOptions(keyboardType = androidx.compose.ui.text.input.KeyboardType.Decimal))
            }
        }
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(stringResource(R.string.meal_prep_ahead), Modifier.weight(1f))
            Switch(prep, { prep = it })
        }
        if (prep) Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            for (n in 0..3) FilterChip(prepBefore == n, { prepBefore = n }, { Text(dayName(start.day.minusDays(n.toLong()))) })
        }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedButton(onClick = cancel, Modifier.weight(1f)) { Text(stringResource(R.string.cancel)) }
            Button(onClick = {
                save(start.copy(title = title.trim(), slot = slot, ingredients = ingredients.trim(),
                    prepDay = if (prep) start.day.minusDays(prepBefore.toLong()) else null,
                    kcal = if (counted) parsed(0) else null, protein = if (counted) parsed(1) ?: 0.0 else null,
                    carbs = if (counted) parsed(2) ?: 0.0 else null, fat = if (counted) parsed(3) ?: 0.0 else null))
            }, Modifier.weight(1f), enabled = title.isNotBlank() && numbersOk) { Text(stringResource(R.string.vault_save)) }
        }
        if (delete != null) TextButton(onClick = delete) { Text(stringResource(R.string.delete), color = MaterialTheme.colorScheme.error) }
    }
}

private val GOAL_KEYS = listOf("kcal", "protein", "carbs", "fat")

/** goal on this phone (settings `meals.goal.*`, same keys as desktop) ; null = none */
fun readGoal(settings: io.github.quezka.quire.sync.Settings): Macros? {
    val v = GOAL_KEYS.map { settings.get("meals.goal.$it")?.toDoubleOrNull() }
    val kcal = v[0]?.takeIf { it > 0 } ?: return null
    return Macros(kcal, v[1] ?: 0.0, v[2] ?: 0.0, v[3] ?: 0.0)
}

@Composable
private fun TodayNutrition(eaten: Macros, goal: Macros?, shownDay: LocalDate?, editGoal: () -> Unit) {
    if (shownDay == null) return
    androidx.compose.material3.Card(Modifier.fillMaxWidth().padding(16.dp, 8.dp)) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Box(contentAlignment = Alignment.Center) {
                    androidx.compose.material3.CircularProgressIndicator(
                        progress = { if (goal == null) 0f else (eaten.kcal / goal.kcal).toFloat().coerceIn(0f, 1f) },
                        modifier = Modifier.size(84.dp), strokeWidth = 8.dp,
                        color = if (goal != null && eaten.kcal > goal.kcal) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.primary,
                        trackColor = MaterialTheme.colorScheme.surfaceVariant)
                    Column(horizontalAlignment = Alignment.CenterHorizontally) {
                        Text("${eaten.kcal.toInt()}", style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold)
                        Text("kcal", style = MaterialTheme.typography.labelSmall)
                    }
                }
                Column(Modifier.weight(1f).padding(start = 16.dp)) {
                    Text(stringResource(R.string.meal_today_eaten), fontWeight = FontWeight.Bold)
                    Text(if (goal == null) stringResource(R.string.meal_no_goal)
                        else if (eaten.kcal <= goal.kcal) stringResource(R.string.meal_kcal_left, (goal.kcal - eaten.kcal).toInt())
                        else stringResource(R.string.meal_kcal_over, (eaten.kcal - goal.kcal).toInt()),
                        color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
                androidx.compose.material3.TextButton(onClick = editGoal) { Text(stringResource(R.string.meal_goal)) }
            }
            if (goal != null) for ((label, have, want) in listOf(
                Triple(R.string.meal_protein, eaten.protein, goal.protein),
                Triple(R.string.meal_carbs, eaten.carbs, goal.carbs),
                Triple(R.string.meal_fat, eaten.fat, goal.fat))) {
                Column {
                    Row { Text(stringResource(label), Modifier.weight(1f)); Text("${have.toInt()} / ${want.toInt()}") }
                    androidx.compose.material3.LinearProgressIndicator(
                        progress = { if (want <= 0) 0f else (have / want).toFloat().coerceIn(0f, 1f) },
                        modifier = Modifier.fillMaxWidth().height(8.dp))
                }
            }
        }
    }
}

@Composable
private fun GoalEditor(settings: io.github.quezka.quire.sync.Settings, done: () -> Unit) {
    val old = readGoal(settings)
    var weight by remember { mutableStateOf(settings.get("meals.body.weight").orEmpty()) }
    var height by remember { mutableStateOf(settings.get("meals.body.height").orEmpty()) }
    var age by remember { mutableStateOf(settings.get("meals.body.age").orEmpty()) }
    var male by remember { mutableStateOf(settings.get("meals.body.sex") == "male") }
    var activity by remember { mutableStateOf(settings.get("meals.body.activity")?.toDoubleOrNull() ?: 1.375) }
    var aim by remember { mutableStateOf(io.github.quezka.quire.domain.Aim.entries.firstOrNull { it.name == settings.get("meals.body.aim") } ?: io.github.quezka.quire.domain.Aim.KEEP) }
    var typed by remember { mutableStateOf(GOAL_KEYS.indices.map { i -> old?.let { listOf(it.kcal, it.protein, it.carbs, it.fat)[i].toInt().toString() } ?: "" }) }
    fun num(v: String) = v.trim().replace(',', '.').toDoubleOrNull()
    val body = run {
        val w = num(weight); val h = num(height); val a = num(age)?.toInt()
        if (w != null && h != null && a != null && w in 25.0..350.0 && h in 100.0..250.0 && a in 12..110)
            io.github.quezka.quire.domain.Body(w, h, a, male, activity, aim) else null
    }
    val decimal = androidx.compose.foundation.text.KeyboardOptions(keyboardType = androidx.compose.ui.text.input.KeyboardType.Decimal)
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Text(stringResource(R.string.meal_goal_from_body), style = MaterialTheme.typography.titleMedium)
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            OutlinedTextField(weight, { weight = it }, Modifier.weight(1f), label = { Text(stringResource(R.string.meal_weight)) }, singleLine = true, keyboardOptions = decimal)
            OutlinedTextField(height, { height = it }, Modifier.weight(1f), label = { Text(stringResource(R.string.meal_height)) }, singleLine = true, keyboardOptions = decimal)
            OutlinedTextField(age, { age = it }, Modifier.weight(1f), label = { Text(stringResource(R.string.meal_age)) }, singleLine = true, keyboardOptions = decimal)
        }
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            FilterChip(!male, { male = false }, { Text(stringResource(R.string.meal_female)) })
            FilterChip(male, { male = true }, { Text(stringResource(R.string.meal_male)) })
        }
        Text(stringResource(R.string.meal_activity))
        Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            for ((v, l) in listOf(1.2 to R.string.meal_activity_1, 1.375 to R.string.meal_activity_2, 1.55 to R.string.meal_activity_3, 1.725 to R.string.meal_activity_4))
                FilterChip(activity == v, { activity = v }, { Text(stringResource(l)) })
        }
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            for ((v, l) in listOf(io.github.quezka.quire.domain.Aim.LOSE to R.string.meal_aim_lose, io.github.quezka.quire.domain.Aim.KEEP to R.string.meal_aim_keep, io.github.quezka.quire.domain.Aim.GAIN to R.string.meal_aim_gain))
                FilterChip(aim == v, { aim = v }, { Text(stringResource(l)) })
        }
        OutlinedButton(onClick = {
            val g = body!!.goal()
            typed = listOf(g.kcal, g.protein, g.carbs, g.fat).map { it.toInt().toString() }
        }, enabled = body != null) { Text(stringResource(R.string.meal_work_out)) }
        Text(stringResource(R.string.meal_goal), style = MaterialTheme.typography.titleMedium)
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            for ((i, label) in listOf(R.string.meal_kcal, R.string.meal_protein, R.string.meal_carbs, R.string.meal_fat).withIndex())
                OutlinedTextField(typed[i], { v -> typed = typed.toMutableList().also { it[i] = v } }, Modifier.weight(1f),
                    label = { Text(stringResource(label), maxLines = 1) }, singleLine = true, keyboardOptions = decimal)
        }
        val kcal = num(typed[0])
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            if (old != null) OutlinedButton(onClick = { GOAL_KEYS.forEach { settings.set("meals.goal.$it", null) }; done() }, Modifier.weight(1f)) {
                Text(stringResource(R.string.meal_goal_remove))
            }
            Button(onClick = {
                GOAL_KEYS.forEachIndexed { i, k -> settings.set("meals.goal.$k", (num(typed[i]) ?: 0.0).toString()) }
                settings.set("meals.body.weight", weight.trim()); settings.set("meals.body.height", height.trim())
                settings.set("meals.body.age", age.trim()); settings.set("meals.body.sex", if (male) "male" else "female")
                settings.set("meals.body.activity", activity.toString()); settings.set("meals.body.aim", aim.name)
                done()
            }, Modifier.weight(1f), enabled = kcal != null && kcal >= 800 && kcal <= 6000) { Text(stringResource(R.string.vault_save)) }
        }
    }
}

/** search saved foods + open food facts, or scan a barcode ; pick -> grams -> add */
@Composable
private fun FoodFinder(settings: io.github.quezka.quire.sync.Settings, add: (io.github.quezka.quire.domain.Food, Double) -> Unit) {
    val store = remember { io.github.quezka.quire.data.FoodStore(settings) }
    val online = remember { io.github.quezka.quire.data.OpenFoodFacts(io.github.quezka.quire.BuildConfig.VERSION_NAME) }
    val scope = androidx.compose.runtime.rememberCoroutineScope()
    var query by remember { mutableStateOf("") }
    var found by remember { mutableStateOf<List<io.github.quezka.quire.domain.Food>>(emptyList()) }
    var busy by remember { mutableStateOf(false) }
    var problem by remember { mutableStateOf<Int?>(null) }
    var chosen by remember { mutableStateOf<io.github.quezka.quire.domain.Food?>(null) }
    var grams by remember { mutableStateOf("100") }
    var saved by remember { mutableIntStateOf(0) }
    val mine = remember(query, saved) { store.matching(query).take(30) }
    fun ask(block: () -> List<io.github.quezka.quire.domain.Food>) {
        busy = true; problem = null
        scope.launch {
            val r = kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.IO) { runCatching(block) }
            busy = false
            r.onSuccess { found = it; if (it.isEmpty()) problem = R.string.meal_food_none; if (it.size == 1 && it[0].barcode.isNotEmpty()) chosen = it[0] }
                .onFailure { problem = R.string.meal_food_offline }
        }
    }
    val scanner = androidx.activity.compose.rememberLauncherForActivityResult(com.journeyapps.barcodescanner.ScanContract()) { r ->
        val code = r.contents ?: return@rememberLauncherForActivityResult
        val known = store.all().firstOrNull { it.barcode == code }
        if (known != null) { chosen = known } else ask { listOfNotNull(online.barcode(code)) }
    }
    androidx.compose.material3.OutlinedCard(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            val c = chosen
            if (c != null) {
                Text(c.label(), fontWeight = FontWeight.Bold)
                Text(stringResource(R.string.meal_per_100g, c.per100g.kcal.toInt(), c.per100g.protein, c.per100g.carbs, c.per100g.fat),
                    color = MaterialTheme.colorScheme.onSurfaceVariant)
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    OutlinedTextField(grams, { grams = it }, Modifier.weight(1f), label = { Text(stringResource(R.string.meal_grams)) }, singleLine = true,
                        keyboardOptions = androidx.compose.foundation.text.KeyboardOptions(keyboardType = androidx.compose.ui.text.input.KeyboardType.Decimal))
                    c.servingG?.let { sv -> FilterChip(false, { grams = sv.toInt().toString() }, { Text(stringResource(R.string.meal_serving, sv.toInt())) }) }
                }
                val g = grams.trim().replace(',', '.').toDoubleOrNull()
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedButton(onClick = { chosen = null }, Modifier.weight(1f)) { Text(stringResource(R.string.cancel)) }
                    Button(onClick = { store.keep(c); add(c, g!!) }, Modifier.weight(1f), enabled = g != null && g > 0 && g < 5000) {
                        Text(g?.let { stringResource(R.string.meal_add_kcal, c.per100g.forGrams(it).kcal.toInt()) } ?: stringResource(R.string.meal_add_food))
                    }
                }
                return@Column
            }
            Row(verticalAlignment = Alignment.CenterVertically) {
                OutlinedTextField(query, { query = it }, Modifier.weight(1f), label = { Text(stringResource(R.string.meal_food_search)) }, singleLine = true,
                    keyboardOptions = androidx.compose.foundation.text.KeyboardOptions(imeAction = androidx.compose.ui.text.input.ImeAction.Search),
                    keyboardActions = androidx.compose.foundation.text.KeyboardActions(onSearch = { if (query.isNotBlank()) ask { online.search(query) } }))
                IconButton(onClick = {
                    scanner.launch(com.journeyapps.barcodescanner.ScanOptions().setDesiredBarcodeFormats(
                        com.journeyapps.barcodescanner.ScanOptions.EAN_13, com.journeyapps.barcodescanner.ScanOptions.EAN_8,
                        com.journeyapps.barcodescanner.ScanOptions.UPC_A, com.journeyapps.barcodescanner.ScanOptions.UPC_E)
                        .setPrompt("").setBeepEnabled(false).setOrientationLocked(false))
                }) { Icon(Icons.Filled.QrCodeScanner, stringResource(R.string.meal_scan)) }
            }
            if (query.isNotBlank()) OutlinedButton(onClick = { ask { online.search(query) } }, enabled = !busy) {
                Text(stringResource(R.string.meal_search_online))
            }
            if (busy) androidx.compose.material3.LinearProgressIndicator(Modifier.fillMaxWidth())
            problem?.let { Text(stringResource(it), color = MaterialTheme.colorScheme.onSurfaceVariant) }
            for (f in found + mine.filterNot { m -> found.any { it.label() == m.label() } }) {
                Row(Modifier.fillMaxWidth().clickable { chosen = f; grams = f.servingG?.toInt()?.toString() ?: "100" }.padding(vertical = 6.dp),
                    verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text(f.label(), maxLines = 1, overflow = androidx.compose.ui.text.style.TextOverflow.Ellipsis)
                        Text("${f.per100g.kcal.toInt()} kcal / 100 g", style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                    if (f in mine) IconButton(onClick = { store.setFavourite(f, !f.favourite); saved++ }) {
                        Icon(if (f.favourite) Icons.Filled.Star else Icons.Outlined.StarBorder, stringResource(R.string.meal_favourite))
                    }
                }
            }
        }
    }
}
