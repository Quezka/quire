package io.github.quezka.quire.domain

import java.security.SecureRandom

/** A saved login in the phone's vault (this phone only, never synced). Same rules as the desktop's domain/vault.py. */
data class Login(
    val id: String,
    val title: String,
    val username: String = "",
    val password: String = "",
    val url: String = "",
    val notes: String = "",
    val updated: String = "",
) {
    fun matches(query: String): Boolean {
        val q = query.trim().lowercase()
        return q.isEmpty() || listOf(title, username, url, notes).any { q in it.lowercase() }
    }
}

object Passwords {
    const val MIN_MASTER = 8
    private const val LOWER = "abcdefghijklmnopqrstuvwxyz"
    private const val UPPER = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    private const val DIGITS = "0123456789"
    private const val SYMBOLS = "!@#$%^&*()-_=+[]{};:,.?"
    private val random = SecureRandom()

    fun generate(length: Int = 20, symbols: Boolean = true): String {
        val n = length.coerceIn(8, 128)
        val kinds = listOfNotNull(LOWER, UPPER, DIGITS, SYMBOLS.takeIf { symbols })
        val all = kinds.joinToString("")
        while (true) {
            val out = (1..n).map { all[random.nextInt(all.length)] }.joinToString("")
            if (kinds.all { k -> out.any { it in k } }) return out
        }
    }

    /** 0 (very weak) to 4 (strong), as the desktop. */
    fun strength(p: String): Int {
        if (p.isEmpty()) return 0
        val kinds = listOf(LOWER, UPPER, DIGITS).count { k -> p.any { it in k } } + (if (p.any { !it.isLetterOrDigit() }) 1 else 0)
        val score = listOf(p.length >= 8, p.length >= 12, p.length >= 16, kinds >= 3).count { it }
        return (score - if (p.toSet().size < 5) 1 else 0).coerceIn(0, 4)
    }
}
