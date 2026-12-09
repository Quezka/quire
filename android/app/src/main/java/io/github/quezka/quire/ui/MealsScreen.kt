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

    Scaffold(containerColor = MaterialTheme.colorScheme.background) { pad ->
        Column(Modifier.fillMaxSize().padding(pad).imePadding()) {
            PageBar(stringResource(if (shopping) R.string.meal_shopping else R.string.nav_meals),
                { when { editing != null -> editing = null; shopping -> shopping = false; else -> back() } }) {
                if (editing == null && !shopping) IconButton(onClick = { shopping = true }) {
                    Icon(Icons.Filled.ShoppingCart, stringResource(R.string.meal_shopping))
                }
            }
            val e = editing
            when {
                e != null -> MealEditor(e, { m -> repo.saveMeal(m); editing = null; local++ },
                    delete = if (e.uid.isEmpty()) null else ({ repo.deleteMeal(e.uid); editing = null; local++ })) { editing = null }
                shopping -> Shopping(week, settings, start)
                else -> {
                    Row(Modifier.fillMaxWidth().padding(horizontal = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                        IconButton(onClick = { start = start.minusDays(7) }) { Icon(Icons.AutoMirrored.Filled.KeyboardArrowLeft, null) }
                        Text("${dayName(start)} – ${dayName(start.plusDays(6))}", Modifier.weight(1f),
                            style = MaterialTheme.typography.titleMedium)
                        IconButton(onClick = { start = start.plusDays(7) }) { Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, null) }
                    }
                    LazyColumn(Modifier.fillMaxSize(), contentPadding = androidx.compose.foundation.layout.PaddingValues(bottom = 32.dp)) {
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
private fun MealEditor(start: Meal, save: (Meal) -> Unit, delete: (() -> Unit)?, cancel: () -> Unit) {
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
        Text(stringResource(R.string.meal_nutrition), style = MaterialTheme.typography.titleSmall)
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
