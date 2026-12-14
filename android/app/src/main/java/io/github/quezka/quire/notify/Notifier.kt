package io.github.quezka.quire.notify

import android.Manifest
import android.app.AlarmManager
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.media.AudioAttributes
import android.net.Uri
import android.os.Build
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import io.github.quezka.quire.MainActivity
import io.github.quezka.quire.R
import io.github.quezka.quire.container
import io.github.quezka.quire.widget.AgendaWidget
import io.github.quezka.quire.domain.ItemKind
import io.github.quezka.quire.domain.Phase
import io.github.quezka.quire.school.SchoolReport
import io.github.quezka.quire.ui.minutes
import kotlinx.coroutines.launch
import java.time.LocalDateTime
import java.time.ZoneId

/** Posts Quire's notifications and wakes the app for reminders and the focus timer. */
class Notifier(private val context: Context) {
    companion object {
        // one channel per kind, each with its own icon (2026-11-14): the user can silence one kind and keep the rest;
        // a channel's sound and importance can't change once created, so old ids are deleted in createChannels()
        const val REMINDERS = "quire_events_v2" // v2: sound + vibration + passes quire quiet (2026-12-14)
        const val WATER = "quire_water"
        const val MEDICINE = "quire_medicine"
        const val SLEEP = "quire_sleep"
        const val FOCUS = "quire_focus"
        const val SCHOOL = "quire_school"
        const val DIGEST = "quire_digest"
        const val NUDGES = "quire_nudges"
        const val NOW = "quire_now"
        private val OLD_CHANNELS = listOf("reminders", "focus", "school", "reminders_chime", "focus_chime", "school_chime", "quire_events")
        const val ACTION_REMIND = "io.github.quezka.quire.REMIND"
        const val ACTION_FOCUS = "io.github.quezka.quire.FOCUS"
        const val ACTION_QUIET = "io.github.quezka.quire.QUIET"
        const val ACTION_QUIET_AGAIN = "io.github.quezka.quire.QUIET_AGAIN"
        const val ACTION_WATER = "io.github.quezka.quire.WATER"
        const val ACTION_MEDICINE = "io.github.quezka.quire.MEDICINE"
        const val ACTION_SLEEP = "io.github.quezka.quire.SLEEP"
        const val ACTION_DIGEST = "io.github.quezka.quire.DIGEST"
        const val ACTION_IDEA = "io.github.quezka.quire.IDEA"
        const val ACTION_DRINK = "io.github.quezka.quire.DRINK"
        const val ACTION_SNOOZE = "io.github.quezka.quire.SNOOZE"
        const val ACTION_TASK_DONE = "io.github.quezka.quire.TASK_DONE"
        const val ACTION_DISMISS = "io.github.quezka.quire.DISMISS"
        const val KEY_IDEA = "idea"
        const val ACTION_NOW = "io.github.quezka.quire.NOW"
        const val ACTION_NUDGE = "io.github.quezka.quire.NUDGE"
        const val ACTION_BATCH = "io.github.quezka.quire.BATCH"
        const val ACTION_FOCUS_ON = "io.github.quezka.quire.FOCUS_ON"
        private const val NOW_ID = 6
        private const val DIGEST_ID = 7
        private const val NUDGE_ID = 8
        private const val BATCH_ID = 9
        private const val SLEEP_ID = 5
        private const val WATER_ID = 4
        private const val MEDICINE_ID = 40  // up to MEDICINE_ID + 19: one per dose, so they don't replace each other
        private const val FOCUS_ID = 2
        private const val SCHOOL_ID = 3
    }

    /** Quire's chime (res/raw/chime.wav, the same sound as on the desktop). */
    private val chime: Uri get() = Uri.parse("android.resource://${context.packageName}/${R.raw.chime}")

    fun createChannels() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return
        val manager = context.getSystemService(NotificationManager::class.java)
        val audio = AudioAttributes.Builder()
            .setUsage(AudioAttributes.USAGE_NOTIFICATION)
            .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
            .build()
        fun channel(id: String, name: Int, importance: Int) =
            NotificationChannel(id, context.getString(name), importance).apply { setSound(chime, audio) }
        OLD_CHANNELS.forEach(manager::deleteNotificationChannel)
        val high = NotificationManager.IMPORTANCE_HIGH
        manager.createNotificationChannels(listOf(
            // event reminders must ring: vibrate + pass do not disturb (quire quiet = priority mode)
            channel(REMINDERS, R.string.channel_reminders, high).apply {
                enableVibration(true); vibrationPattern = longArrayOf(0, 300, 200, 300)
                setBypassDnd(true); lockscreenVisibility = android.app.Notification.VISIBILITY_PUBLIC
            },
            channel(WATER, R.string.channel_water, high),
            channel(MEDICINE, R.string.channel_medicine, high),
            channel(SLEEP, R.string.channel_sleep, high),
            channel(FOCUS, R.string.channel_focus, high),
            channel(NUDGES, R.string.channel_nudges, high),
            channel(DIGEST, R.string.channel_digest, NotificationManager.IMPORTANCE_DEFAULT),
            channel(SCHOOL, R.string.channel_school, NotificationManager.IMPORTANCE_DEFAULT),
            // the lock-screen glance: always there, never a sound
            NotificationChannel(NOW, context.getString(R.string.channel_now), NotificationManager.IMPORTANCE_LOW)
                .apply { setSound(null, null); setShowBadge(false); lockscreenVisibility = android.app.Notification.VISIBILITY_PUBLIC },
        ))
    }

    fun allowed(): Boolean = NotificationManagerCompat.from(context).areNotificationsEnabled() &&
        (Build.VERSION.SDK_INT < 33 ||
            ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED)

    private fun openApp(tab: Int = 0): PendingIntent = PendingIntent.getActivity(context, tab,
        Intent(context, MainActivity::class.java).putExtra("tab", tab)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP),
        PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)

    @Suppress("MissingPermission")
    private fun post(id: Int, builder: NotificationCompat.Builder) {
        // every quire notif: high priority, accent colour, shown in full on the lock screen
        builder.setPriority(NotificationCompat.PRIORITY_HIGH)
            .setColor(ContextCompat.getColor(context, R.color.notification_accent))
            .setVisibility(NotificationCompat.VISIBILITY_PUBLIC)
        if (allowed()) NotificationManagerCompat.from(context).notify(id, builder.build())
    }

    fun reminder(r: Reminder, now: LocalDateTime) {
        val left = java.time.Duration.between(now, r.starts).toMinutes().toInt().coerceAtLeast(0)
        val kind = context.getString(when (r.item.kind) {
            ItemKind.CLASS -> R.string.kind_class
            ItemKind.EVENT -> R.string.kind_event
            ItemKind.ROUTINE -> R.string.kind_routine
            ItemKind.SHIFT -> R.string.kind_shift
        })
        val travel = Prep.travelMinutes(r.item.details)
        val leave = left - travel
        val `when` = when {
            travel > 0 && leave <= 0 -> context.getString(R.string.leave_now)
            travel > 0 -> context.resources.getQuantityString(R.plurals.leave_in, leave, leave)
            left <= 0 -> context.getString(R.string.starting_now)
            else -> context.resources.getQuantityString(R.plurals.starts_in, left, left)
        }
        val place = listOf(r.item.room).filter { it.isNotBlank() }
        val line = (listOf("$kind · ${minutes(r.item.start)}", `when`) + place).joinToString(" · ")
        val bring = Prep.bring(r.item.details)
        val big = if (bring.isEmpty()) line else line + "\n" + context.getString(R.string.bring, bring.joinToString(", "))
        val id = r.key.hashCode()
        val startsAt = r.starts.atZone(ZoneId.systemDefault()).toInstant().toEpochMilli()
        post(id, NotificationCompat.Builder(context, REMINDERS)
            .setSmallIcon(R.drawable.ic_n_event)
            .setContentTitle(r.item.title)
            .setContentText(line)
            .setStyle(NotificationCompat.BigTextStyle().bigText(big))
            .setCategory(NotificationCompat.CATEGORY_EVENT)
            .setWhen(startsAt).setShowWhen(true)
            .setTimeoutAfter((startsAt - System.currentTimeMillis()).coerceAtLeast(0) + 15 * 60_000L) // gone once it's on
            // no group: bundled children can post silently => each event alerts on its own
            .setOnlyAlertOnce(false).setDefaults(NotificationCompat.DEFAULT_VIBRATE)
            .addAction(0, context.getString(R.string.snooze_5), reminderAction(ACTION_SNOOZE, r.key, id))
            .addAction(0, context.getString(R.string.got_it), reminderAction(ACTION_DISMISS, r.key, id))
            .setContentIntent(openApp(0)).setAutoCancel(true))
    }

    private fun reminderAction(action: String, key: String, id: Int): PendingIntent = PendingIntent.getBroadcast(
        context, (action + key).hashCode(),
        Intent(context, AlarmReceiver::class.java).setAction(action).putExtra("key", key).putExtra("id", id),
        PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)

    fun focusEnded(ended: Phase, next: Phase, continuing: Boolean) {
        val title = context.getString(if (ended == Phase.WORK) R.string.focus_done else R.string.break_over)
        val text = context.getString(when (next) {
            Phase.WORK -> if (continuing) R.string.next_focus_running else R.string.next_focus_ready
            Phase.SHORT_BREAK -> if (continuing) R.string.short_break_running else R.string.short_break_ready
            Phase.LONG_BREAK -> if (continuing) R.string.long_break_running else R.string.long_break_ready
        })
        post(FOCUS_ID, NotificationCompat.Builder(context, FOCUS)
            .setSmallIcon(R.drawable.ic_n_focus).setContentTitle(title).setContentText(text)
            .setCategory(NotificationCompat.CATEGORY_ALARM)
            .setContentIntent(openApp(MainActivity.TAB_FOCUS)).setAutoCancel(true))
    }

    fun focusBlockDone() {
        post(FOCUS_ID, NotificationCompat.Builder(context, FOCUS)
            .setSmallIcon(R.drawable.ic_n_focus).setContentTitle(context.getString(R.string.focus_block_done))
            .setContentText(context.getString(R.string.focus_block_done_text))
            .setCategory(NotificationCompat.CATEGORY_ALARM)
            .setContentIntent(openApp(MainActivity.TAB_FOCUS)).setAutoCancel(true))
    }

    // ---- the assistant ----

    @Suppress("MissingPermission")
    fun nowNext(now: io.github.quezka.quire.domain.AgendaItem?, next: io.github.quezka.quire.domain.AgendaItem?,
                step: io.github.quezka.quire.domain.Task?, drunk: Int, goal: Int, live: Boolean = false) {
        val title = when {
            now != null -> context.getString(R.string.glance_now, now.title, minutes(now.end))
            next != null -> context.getString(R.string.glance_next, next.title, minutes(next.start))
            step != null -> context.getString(R.string.glance_step, step.title)
            else -> context.getString(R.string.glance_free)
        }
        val lines = buildList {
            if (now != null && next != null) add(context.getString(R.string.glance_then, next.title, minutes(next.start)))
            if (step != null && (now != null || next != null)) add(context.getString(R.string.glance_step, step.title))
            add(context.getString(R.string.glance_water, drunk / 1000.0, goal / 1000.0))
        }
        val builder = NotificationCompat.Builder(context, NOW)
            .setSmallIcon(R.drawable.ic_n_now).setContentTitle(title).setContentText(lines.joinToString(" · "))
            .setStyle(NotificationCompat.BigTextStyle().bigText(lines.joinToString("\n")))
            .setOngoing(true).setSilent(true).setShowWhen(false).setOnlyAlertOnce(true)
            .setPriority(NotificationCompat.PRIORITY_LOW).setVisibility(NotificationCompat.VISIBILITY_PUBLIC)
            .setColor(ContextCompat.getColor(context, R.color.notification_accent))
            .setContentIntent(openApp(0))
            .addAction(ideaReplyAction())
        if (live) {
            // android 16 live update: same extras as NotificationCompat.setRequestPromotedOngoing / setShortCriticalText
            // (compileSdk 35 => keys by name) ; promoted => shown on the always-on display + status bar chip
            // ! must stay ongoing, titled, not colorized, BigText style
            builder.extras.putBoolean("android.requestPromotedOngoing", true)
            val chip = when {
                now != null -> minutes(now.end)
                next != null -> minutes(next.start)
                else -> null
            }
            if (chip != null) builder.extras.putCharSequence("android.shortCriticalText", chip)
        }
        if (allowed()) NotificationManagerCompat.from(context).notify(NOW_ID, builder.build())
    }

    /** android 16+: false when the user turned live updates off for quire (system settings) */
    fun canPromote(): Boolean {
        if (Build.VERSION.SDK_INT < 36) return false
        val manager = context.getSystemService(NotificationManager::class.java)
        return runCatching { manager.javaClass.getMethod("canPostPromotedNotifications").invoke(manager) as Boolean }.getOrDefault(true)
    }

    fun cancelNow() = NotificationManagerCompat.from(context).cancel(NOW_ID)

    /** "Idea" on the lock-screen glance: type it in the notification, saved without opening the app. */
    private fun ideaReplyAction(): NotificationCompat.Action {
        val input = androidx.core.app.RemoteInput.Builder(KEY_IDEA).setLabel(context.getString(R.string.idea_jot)).build()
        val intent = PendingIntent.getBroadcast(context, ACTION_IDEA.hashCode(),
            Intent(context, AlarmReceiver::class.java).setAction(ACTION_IDEA),
            PendingIntent.FLAG_MUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        return NotificationCompat.Action.Builder(R.drawable.ic_widget_idea, context.getString(R.string.shortcut_idea), intent)
            .addRemoteInput(input).setAllowGeneratedReplies(false).build()
    }

    /** The digest's lines: for the notification and for the Digest button on Today. The main thing first. */
    /** The digest as short spoken sentences, like someone telling you about your day (same as the desktop's). */
    fun digestLines(p: AssistantManager.DigestParts): List<String> = buildList {
        fun join(xs: List<String>) = if (xs.size <= 1) xs.joinToString("") else
            context.getString(R.string.digest_and, xs.dropLast(1).joinToString(", "), xs.last())
        add(context.getString(if (p.morning) R.string.digest_intro_today else R.string.digest_intro_tomorrow))
        p.main?.let { add(context.getString(R.string.digest_main, it)) }
        // every class/event/shift (cap 12 + "more"); routines folded into one line <- they pushed events out
        val routine = io.github.quezka.quire.domain.ItemKind.ROUTINE
        val allDay = p.items.filter { it.kind != routine && it.end - it.start >= 24 * 60 }
        val timed = p.items.filter { it.kind != routine && it.end - it.start < 24 * 60 }.sortedBy { it.start }
        if (allDay.isEmpty() && timed.isEmpty())
            add(context.getString(if (p.morning) R.string.digest_free_today else R.string.digest_free_tomorrow))
        for (i in allDay) add(context.getString(R.string.digest_all_day, i.title))
        val shown = timed.take(12)
        if (shown.size == 1) add(context.getString(R.string.digest_one, minutes(shown[0].start), shown[0].title))
        else shown.forEachIndexed { n, i ->
            val res = when (n) { 0 -> R.string.digest_first; shown.lastIndex -> R.string.digest_last; else -> R.string.digest_then }
            add(context.getString(res, minutes(i.start), i.title))
        }
        if (timed.size > 12) add(context.getString(R.string.digest_more, timed.size - 12))
        p.items.filter { it.kind == routine }.sortedBy { it.start }.takeIf { it.isNotEmpty() }?.let { r ->
            add(context.getString(R.string.digest_routines, join(r.map { context.getString(R.string.digest_at, minutes(it.start), it.title) })))
        }
        if (p.meals.isNotEmpty()) {
            val slot = mapOf("breakfast" to R.string.digest_for_breakfast, "lunch" to R.string.digest_for_lunch,
                "dinner" to R.string.digest_for_dinner, "snack" to R.string.digest_as_snack)
            add(context.getString(R.string.digest_meals, join(p.meals.map { "${it.title} ${context.getString(slot[it.slot] ?: R.string.digest_for_dinner)}" })))
        }
        if (p.prep.isNotEmpty()) add(context.getString(R.string.digest_prep, join(p.prep)))
        val due = p.due.filter { it.title != p.main }.take(4).map { it.title }
        if (due.size == 1) add(context.getString(R.string.digest_task, due[0]))
        else if (due.isNotEmpty()) add(context.getString(R.string.digest_tasks, join(due)))
        if (p.overdue > 0) add(context.resources.getQuantityString(R.plurals.digest_overdue, p.overdue, p.overdue))
        val ideas = p.ideas.take(5)
        if (ideas.size == 1) add(context.getString(R.string.digest_idea, ideas[0]))
        else if (ideas.isNotEmpty()) add(context.getString(R.string.digest_ideas, join(ideas)))
        p.resurfaced?.let { add(context.getString(R.string.digest_idea_back, it.text.lineSequence().first())) }
        for ((app, count) in p.held.take(6)) add(context.getString(R.string.digest_held, app, count))
        add(context.getString(if (p.morning) R.string.digest_bye_morning else R.string.digest_bye_evening))
    }

    fun digestTitle(morning: Boolean): String =
        context.getString(if (morning) R.string.digest_morning else R.string.digest_evening)

    fun digest(p: AssistantManager.DigestParts) {
        val lines = digestLines(p)
        val style = NotificationCompat.InboxStyle()
        lines.forEach(style::addLine)
        val builder = NotificationCompat.Builder(context, DIGEST)
            .setSmallIcon(R.drawable.ic_n_digest)
            .setContentTitle(digestTitle(p.morning))
            .setContentText(lines.firstOrNull().orEmpty()).setStyle(style)
            .setContentIntent(openApp(0)).setAutoCancel(true)
        if (!p.morning) builder.addAction(0, context.getString(R.string.plan_tomorrow), PendingIntent.getActivity(context, 77,
            Intent(context, io.github.quezka.quire.capture.PlanTomorrowActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT))
        post(DIGEST_ID, builder)
    }

    fun nudge(task: io.github.quezka.quire.domain.Task) {
        val start = PendingIntent.getBroadcast(context, ACTION_FOCUS_ON.hashCode(),
            Intent(context, AlarmReceiver::class.java).setAction(ACTION_FOCUS_ON).putExtra("task", task.uid),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        val done = PendingIntent.getBroadcast(context, ACTION_TASK_DONE.hashCode(),
            Intent(context, AlarmReceiver::class.java).setAction(ACTION_TASK_DONE).putExtra("task", task.uid),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        val text = context.getString(R.string.nudge_text, task.title)
        post(NUDGE_ID, NotificationCompat.Builder(context, NUDGES)
            .setSmallIcon(R.drawable.ic_n_nudge)
            .setContentTitle(context.getString(R.string.nudge_title))
            .setContentText(text)
            .setStyle(NotificationCompat.BigTextStyle().bigText(text + "\n" +
                context.getString(R.string.nudge_tiny, io.github.quezka.quire.domain.Assistant.TINY_STEP_MINUTES)))
            .addAction(0, context.getString(R.string.nudge_start), start)
            .addAction(0, context.getString(R.string.done), done)
            .setContentIntent(openApp(2)).setAutoCancel(true))
    }


    fun batch(lines: List<Pair<String, Int>>, latest: List<io.github.quezka.quire.domain.Assistant.Held>) {
        val style = NotificationCompat.InboxStyle()
        for ((app, count) in lines.take(6)) style.addLine(context.getString(R.string.digest_held, app, count))
        for (h in latest.reversed()) style.addLine("${h.app}: ${h.title}".take(80))
        post(BATCH_ID, NotificationCompat.Builder(context, DIGEST)
            .setSmallIcon(R.drawable.ic_n_digest)
            .setContentTitle(context.getString(R.string.batch_title, lines.sumOf { it.second }))
            .setContentText(lines.joinToString(", ") { it.first }).setStyle(style).setAutoCancel(true))
    }

    fun windDown(bedtime: Int) {
        post(SLEEP_ID, NotificationCompat.Builder(context, SLEEP)
            .setSmallIcon(R.drawable.ic_n_sleep).setCategory(NotificationCompat.CATEGORY_REMINDER)
            .setContentTitle(context.getString(R.string.sleep_wind_down_title))
            .setContentText(context.getString(R.string.sleep_wind_down_text, minutes(bedtime)))
            .setContentIntent(openApp(0)).setAutoCancel(true))
    }

    fun water(drunk: Int, goal: Int) {
        post(WATER_ID, NotificationCompat.Builder(context, WATER)
            .setSmallIcon(R.drawable.ic_n_water).setCategory(NotificationCompat.CATEGORY_REMINDER)
            .setContentTitle(context.getString(R.string.water_reminder_title))
            .setContentText(context.getString(R.string.water_reminder_text, drunk, goal))
            .addAction(R.drawable.ic_n_water, context.getString(R.string.water_drank_glass), PendingIntent.getBroadcast(
                context, ACTION_DRINK.hashCode(), Intent(context, AlarmReceiver::class.java).setAction(ACTION_DRINK),
                PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT))
            .setContentIntent(openApp(0)).setAutoCancel(true))
    }

    fun cancelWater() = NotificationManagerCompat.from(context).cancel(WATER_ID)

    /** Short confirmation after logging a glass without opening the app. */
    fun drankToast(drunk: Int, goal: Int) {
        android.widget.Toast.makeText(context, context.getString(R.string.water_reminder_text, drunk, goal),
            android.widget.Toast.LENGTH_SHORT).show()
    }

    fun medicine(name: String, dose: String, planned: Int) {
        val what = if (dose.isBlank()) name else "$name · $dose"
        post(MEDICINE_ID + Math.floorMod((name + planned).hashCode(), 20), NotificationCompat.Builder(context, MEDICINE)
            .setSmallIcon(R.drawable.ic_n_medicine).setCategory(NotificationCompat.CATEGORY_REMINDER)
            .setContentTitle(context.getString(R.string.medicine_reminder_title))
            .setContentText(context.getString(R.string.medicine_reminder_text, what, minutes(planned)))
            .setContentIntent(openApp(0)).setAutoCancel(true))
    }

    fun school(report: SchoolReport) {
        if (!report.hasNews) return
        val lines = buildList {
            for (g in report.newGrades.take(4)) add(context.getString(R.string.new_grade_line, g.subject, g.display))
            for (t in report.newTasks.take(4)) add(context.getString(R.string.new_task_line, t))
            for (n in report.newNotices.take(3)) add(context.getString(R.string.new_notice_line, n))
            if (report.newAbsences > 0) add(context.resources.getQuantityString(R.plurals.new_absences,
                report.newAbsences, report.newAbsences))
        }
        val style = NotificationCompat.InboxStyle()
        lines.forEach(style::addLine)
        post(SCHOOL_ID, NotificationCompat.Builder(context, SCHOOL)
            .setSmallIcon(R.drawable.ic_n_school)
            .setContentTitle(context.getString(R.string.news_from_school))
            .setContentText(lines.first()).setStyle(style)
            .setContentIntent(openApp(MainActivity.TAB_SCHOOL)).setAutoCancel(true))
    }

    // ---- alarms ----

    private val alarms get() = context.getSystemService(AlarmManager::class.java)

    private fun pending(action: String) = PendingIntent.getBroadcast(context, action.hashCode(),
        Intent(context, AlarmReceiver::class.java).setAction(action),
        PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)

    /** Wake at [at] (exactly, when the phone allows it). Null cancels. */
    fun wakeAt(action: String, at: LocalDateTime?) {
        val intent = pending(action)
        if (at == null) { alarms.cancel(intent); return }
        val millis = at.atZone(ZoneId.systemDefault()).toInstant().toEpochMilli()
        val exact = Build.VERSION.SDK_INT < 31 || alarms.canScheduleExactAlarms()
        if (exact) alarms.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, millis, intent)
        else alarms.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, millis, intent)
    }
}

/** Alarms for reminders and the focus timer; also re-plans after a restart or clock change. */
class AlarmReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        val container = context.container
        when (intent.action) {
            Notifier.ACTION_FOCUS -> container.focus.tick()
            Notifier.ACTION_QUIET, Notifier.ACTION_QUIET_AGAIN -> Unit
            Notifier.ACTION_WATER -> container.water.check()
            Notifier.ACTION_MEDICINE -> container.medicines.check()
            Notifier.ACTION_SLEEP -> container.sleepNudge.check()
            Notifier.ACTION_DIGEST -> container.assistant.digest()
            Notifier.ACTION_NUDGE -> container.assistant.nudge()
            Notifier.ACTION_BATCH -> container.assistant.batch()
            Notifier.ACTION_NOW -> Unit
            Notifier.ACTION_SNOOZE -> {
                intent.getStringExtra("key")?.let { container.reminders.snooze(it) }
                androidx.core.app.NotificationManagerCompat.from(context).cancel(intent.getIntExtra("id", 0))
            }
            Notifier.ACTION_TASK_DONE -> {
                intent.getStringExtra("task")?.let { container.repository.setDone(it, true) }
                androidx.core.app.NotificationManagerCompat.from(context).cancel(8)
            }
            Notifier.ACTION_DISMISS ->
                androidx.core.app.NotificationManagerCompat.from(context).cancel(intent.getIntExtra("id", 0))
            Notifier.ACTION_DRINK -> {
                val drunk = container.water.drinkGlass()
                container.notifier.cancelWater()
                container.notifier.drankToast(drunk, container.water.profile().reminderGoal)
            }
            Notifier.ACTION_IDEA -> {
                val text = androidx.core.app.RemoteInput.getResultsFromIntent(intent)?.getCharSequence(Notifier.KEY_IDEA)
                if (!text.isNullOrBlank()) container.repository.addIdea(text.toString())
                // updateNow below re-posts the glance, which clears the reply spinner
            }
            Notifier.ACTION_FOCUS_ON -> {
                // the nudge's button: focus on that task now
                container.focus.focusOn(intent.getStringExtra("task"))
                if (!container.focus.timer.running) container.focus.toggle()
                androidx.core.app.NotificationManagerCompat.from(context).cancel(8)
            }
            else -> container.reminders.fire()
        }
        container.reminders.plan()
        container.quiet.update()
        container.water.plan()
        container.sleepNudge.plan()
        container.focus.planAlarm()
        container.assistant.plan()
        container.assistant.updateNow()
        // A start passed, or the clock or time zone changed.
        val pending = goAsync()
        AgendaWidget.scope.launch { try { AgendaWidget.refreshNow(context) } finally { pending.finish() } }
    }
}
