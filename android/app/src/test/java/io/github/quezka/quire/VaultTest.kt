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
