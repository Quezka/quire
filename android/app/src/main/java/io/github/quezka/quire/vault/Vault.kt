package io.github.quezka.quire.vault

import io.github.quezka.quire.domain.Login
import io.github.quezka.quire.domain.Passwords
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.security.SecureRandom
import java.time.LocalDateTime
import java.time.temporal.ChronoUnit
import javax.crypto.AEADBadTagException
import javax.crypto.Cipher
import javax.crypto.SecretKeyFactory
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.PBEKeySpec
import javax.crypto.spec.SecretKeySpec

/**
 * The phone's password vault: one file in the app's private storage (excluded from Android backup), never synced.
 * PBKDF2-SHA256 (310 000 rounds) turns the master password into an AES-256-GCM key.
 * File = "QVLTA" + salt (16) + nonce (12) + sealed JSON. Unlocked = key + logins in memory until lock or 5 idle minutes.
 */
class Vault(private val file: File, private val rounds: Int = 310_000, private val now: () -> Long = System::currentTimeMillis) {
    class Problem(val reason: Reason) : Exception(reason.name)
    enum class Reason { SHORT, DIFFERENT, WRONG, EXISTS, DAMAGED, LOCKED, NO_NAME }

    private var key: ByteArray? = null
    private var salt = ByteArray(0)
    private var logins = listOf<Login>()
    private var touched = 0L
    private val random = SecureRandom()

    val unlocked get() = key != null
    fun exists() = file.exists()

    fun create(master: String, again: String) {
        if (exists()) throw Problem(Reason.EXISTS)
        if (master != again) throw Problem(Reason.DIFFERENT)
        if (master.length < Passwords.MIN_MASTER) throw Problem(Reason.SHORT)
        salt = ByteArray(SALT).also(random::nextBytes)
        key = derive(master, salt)
        logins = emptyList()
        save()
        touch()
    }

    fun unlock(master: String) {
        val blob = file.readBytes()
        if (blob.size < MAGIC.size + SALT + NONCE || !blob.copyOfRange(0, MAGIC.size).contentEquals(MAGIC)) throw Problem(Reason.DAMAGED)
        val s = blob.copyOfRange(MAGIC.size, MAGIC.size + SALT)
        val k = derive(master, s)
        val plain = try { open(k, blob.copyOfRange(MAGIC.size + SALT, blob.size)) } catch (_: AEADBadTagException) { throw Problem(Reason.WRONG) }
        val rows = JSONObject(String(plain, Charsets.UTF_8)).optJSONArray("logins") ?: JSONArray()
        logins = (0 until rows.length()).map { i ->
            val o = rows.getJSONObject(i)
            Login(o.getString("id"), o.getString("title"), o.optString("username"), o.optString("password"),
                o.optString("url"), o.optString("notes"), o.optString("updated"))
        }
        key = k
        salt = s
        touch()
    }

    fun lock() { key?.fill(0); key = null; logins = emptyList() }
    fun touch() { touched = now() }
    fun lockIfIdle(): Boolean {
        if (unlocked && now() - touched >= IDLE_MS) { lock(); return true }
        return false
    }

    fun logins(query: String = ""): List<Login> {
        need(); touch()
        return logins.filter { it.matches(query) }.sortedBy { it.title.lowercase() }
    }

    fun save(id: String?, title: String, username: String, password: String, url: String, notes: String): Login {
        need()
        if (title.isBlank()) throw Problem(Reason.NO_NAME)
        val login = Login(id ?: java.util.UUID.randomUUID().toString().replace("-", "").take(16), title.trim(), username.trim(),
            password, url.trim(), notes, LocalDateTime.now().truncatedTo(ChronoUnit.SECONDS).toString())
        logins = logins.filter { it.id != login.id } + login
        save(); touch()
        return login
    }

    fun delete(id: String) { need(); logins = logins.filter { it.id != id }; save(); touch() }
    fun restore(login: Login) { need(); logins = logins.filter { it.id != login.id } + login; save() }

    private fun need() { if (key == null) throw Problem(Reason.LOCKED) }

    private fun save() {
        val rows = JSONArray()
        for (l in logins) rows.put(JSONObject().put("id", l.id).put("title", l.title).put("username", l.username)
            .put("password", l.password).put("url", l.url).put("notes", l.notes).put("updated", l.updated))
        val sealed = seal(key!!, JSONObject().put("logins", rows).toString().toByteArray(Charsets.UTF_8))
        file.parentFile?.mkdirs()
        val partial = File(file.path + ".partial")
        partial.outputStream().use { it.write(MAGIC + salt + sealed); it.fd.sync() }
        if (!partial.renameTo(file)) { file.delete(); partial.renameTo(file) }
    }

    private fun derive(master: String, salt: ByteArray): ByteArray {
        val spec = PBEKeySpec(master.toCharArray(), salt, rounds, 256)
        return SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256").generateSecret(spec).encoded.also { spec.clearPassword() }
    }

    private fun seal(key: ByteArray, plain: ByteArray): ByteArray {
        val nonce = ByteArray(NONCE).also(random::nextBytes)
        val c = Cipher.getInstance("AES/GCM/NoPadding")
        c.init(Cipher.ENCRYPT_MODE, SecretKeySpec(key, "AES"), GCMParameterSpec(128, nonce))
        c.updateAAD(AAD)
        return nonce + c.doFinal(plain)
    }

    private fun open(key: ByteArray, sealed: ByteArray): ByteArray {
        val c = Cipher.getInstance("AES/GCM/NoPadding")
        c.init(Cipher.DECRYPT_MODE, SecretKeySpec(key, "AES"), GCMParameterSpec(128, sealed, 0, NONCE))
        c.updateAAD(AAD)
        return c.doFinal(sealed, NONCE, sealed.size - NONCE)
    }

    companion object {
        private val MAGIC = "QVLTA".toByteArray()
        private val AAD = "quire-vault".toByteArray()
        private const val SALT = 16
        private const val NONCE = 12
        const val IDLE_MS = 5 * 60 * 1000L
    }
}
