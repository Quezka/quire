package io.github.quezka.quire

import io.github.quezka.quire.domain.Passwords
import io.github.quezka.quire.vault.Vault
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import java.io.File

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34], application = android.app.Application::class) // org.json is real only under robolectric
class VaultTest {
    private fun file() = File.createTempFile("quire", ".vault").also { it.delete(); it.deleteOnExit() }

    @Test fun createSaveLockUnlockAndWrongPassword() {
        val f = file()
        val v = Vault(f, rounds = 1000)
        assertEquals(Vault.Reason.SHORT, runCatching { v.create("short", "short") }.exceptionOrNull().let { (it as Vault.Problem).reason })
        v.create("correct horse", "correct horse")
        v.save(null, "Bank", "me", "s3cret!", "", "")
        assertFalse(String(f.readBytes(), Charsets.ISO_8859_1).contains("s3cret"))
        v.lock()
        val again = Vault(f, rounds = 1000)
        assertEquals(Vault.Reason.WRONG, (runCatching { again.unlock("wrong horse") }.exceptionOrNull() as Vault.Problem).reason)
        again.unlock("correct horse")
        assertEquals("s3cret!", again.logins("bank").single().password)
    }

    @Test fun idleLock() {
        var t = 0L
        val v = Vault(file(), rounds = 1000) { t }
        v.create("a master pw", "a master pw")
        t = Vault.IDLE_MS - 1
        assertFalse(v.lockIfIdle())
        t = Vault.IDLE_MS + 1
        assertTrue(v.lockIfIdle())
        assertFalse(v.unlocked)
    }

    @Test fun generatorAndStrength() {
        val p = Passwords.generate(24)
        assertEquals(24, p.length)
        assertEquals(4, Passwords.strength(p))
        assertTrue(Passwords.strength("abc") <= 1)
    }
}

class MealsRulesTest {
    @org.junit.Test fun shoppingListMatchesDesktop() {
        val d = java.time.LocalDate.of(2026, 12, 1)
        val meals = listOf(io.github.quezka.quire.domain.Meal("a", d, "dinner", "Pasta", "- Pasta\n- tomatoes\n"),
            io.github.quezka.quire.domain.Meal("b", d, "lunch", "Salad", "Tomatoes\nfeta"),
            io.github.quezka.quire.domain.Meal("c", d.plusDays(1), "breakfast", "Eggs", "eggs"))
        org.junit.Assert.assertEquals(listOf("Tomatoes" to 2, "feta" to 1, "Pasta" to 1, "eggs" to 1),
            io.github.quezka.quire.domain.Meals.shoppingList(meals))
    }
}
