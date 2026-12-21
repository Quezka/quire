package io.github.quezka.quire.ask

import kotlinx.coroutines.flow.Flow

enum class ModelState { CHECKING, READY, DOWNLOADABLE, DOWNLOADING, UNAVAILABLE }

enum class AskProblem { BUSY, QUOTA, BACKGROUND, TOO_LONG, UNAVAILABLE, DISK, UNCLEAR, OTHER }

class ModelException(val problem: AskProblem, cause: Throwable? = null) : Exception(problem.name, cause)

/** port: any model on phone ; ! no network model behind it <- user data in prompt */
interface LanguageModel {
    suspend fun state(): ModelState
    /** `0..1`, or null = size unknown ; flow ends = done ; throws [ModelException] */
    fun download(): Flow<Float?>
    suspend fun warmUp()
    /** whole text so far on each emit ; throws [ModelException] */
    fun reply(system: String, prompt: String): Flow<String>
}
