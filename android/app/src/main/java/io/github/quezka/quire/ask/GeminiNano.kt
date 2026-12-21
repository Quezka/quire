package io.github.quezka.quire.ask

import android.util.Log
import com.google.mlkit.genai.common.DownloadStatus
import com.google.mlkit.genai.common.FeatureStatus
import com.google.mlkit.genai.common.GenAiException
import com.google.mlkit.genai.prompt.Generation
import com.google.mlkit.genai.prompt.GenerativeModel
import com.google.mlkit.genai.prompt.SystemInstruction
import com.google.mlkit.genai.prompt.TextPart
import com.google.mlkit.genai.prompt.generateContentRequest
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.catch
import kotlinx.coroutines.flow.flow

/** gemini nano via aicore (ml kit prompt api) ; runs on phone, model owned by android */
class GeminiNano : LanguageModel {
    private val model: GenerativeModel by lazy { Generation.getClient() }

    override suspend fun state(): ModelState = try {
        when (model.checkStatus()) {
            FeatureStatus.AVAILABLE -> ModelState.READY
            FeatureStatus.DOWNLOADABLE -> ModelState.DOWNLOADABLE
            FeatureStatus.DOWNLOADING -> ModelState.DOWNLOADING
            else -> ModelState.UNAVAILABLE
        }
    } catch (e: CancellationException) { throw e
    } catch (e: Exception) {
        Log.w(TAG, "Checking Gemini Nano failed", e)
        ModelState.UNAVAILABLE
    }

    override fun download(): Flow<Float?> = flow {
        var total = 0L
        model.download().collect { s ->
            when (s) {
                is DownloadStatus.DownloadStarted -> { total = s.bytesToDownload; emit(null) }
                is DownloadStatus.DownloadProgress ->
                    emit(if (total > 0) (s.totalBytesDownloaded.toFloat() / total).coerceIn(0f, 1f) else null)
                is DownloadStatus.DownloadFailed -> throw s.e
                else -> emit(1f)
            }
        }
    }.catch { throw translated(it) }

    override suspend fun warmUp() {
        try { model.warmup() } catch (e: CancellationException) { throw e
        } catch (e: Exception) { Log.w(TAG, "Warming up failed", e) }
    }

    override fun reply(system: String, prompt: String): Flow<String> = flow {
        val withSystem = try { model.isSystemPromptAvailable() } catch (e: CancellationException) { throw e
        } catch (e: Exception) { false }
        val request = if (withSystem) generateContentRequest(SystemInstruction(system), TextPart(prompt)) {
            temperature = TEMPERATURE; maxOutputTokens = MAX_OUTPUT
        } else generateContentRequest(TextPart("$system\n\n$prompt")) {
            temperature = TEMPERATURE; maxOutputTokens = MAX_OUTPUT
        }
        val text = StringBuilder()
        model.generateContentStream(request).collect { chunk ->
            text.append(chunk.candidates.firstOrNull()?.text.orEmpty())
            emit(text.toString())
        }
    }.catch { throw translated(it) }

    private fun translated(e: Throwable): Throwable {
        if (e is CancellationException || e is ModelException) return e
        // ! never log prompt | reply <- user data
        Log.w(TAG, "Gemini Nano failed", e)
        return ModelException(when ((e as? GenAiException)?.errorCode) {
            GenAiException.ErrorCode.BUSY -> AskProblem.BUSY
            GenAiException.ErrorCode.PER_APP_BATTERY_USE_QUOTA_EXCEEDED -> AskProblem.QUOTA
            GenAiException.ErrorCode.BACKGROUND_USE_BLOCKED -> AskProblem.BACKGROUND
            GenAiException.ErrorCode.REQUEST_TOO_LARGE -> AskProblem.TOO_LONG
            GenAiException.ErrorCode.NOT_ENOUGH_DISK_SPACE -> AskProblem.DISK
            GenAiException.ErrorCode.NOT_AVAILABLE, GenAiException.ErrorCode.NEEDS_SYSTEM_UPDATE,
            GenAiException.ErrorCode.FEATURE_NOT_FOUND, GenAiException.ErrorCode.AICORE_INCOMPATIBLE,
            GenAiException.ErrorCode.NOT_SUPPORTED -> AskProblem.UNAVAILABLE
            else -> AskProblem.OTHER
        }, e)
    }

    private companion object {
        const val TAG = "QuireAsk"
        const val TEMPERATURE = 0.2f // low <- line protocol must hold
        const val MAX_OUTPUT = 256
    }
}
