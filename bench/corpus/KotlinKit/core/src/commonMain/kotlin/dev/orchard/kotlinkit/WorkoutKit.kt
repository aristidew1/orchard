// WorkoutKit: the facade the SwiftUI host app calls (Apache-2.0).
package dev.orchard.kotlinkit

import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.onEach
import kotlinx.coroutines.flow.fold
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeout
import kotlinx.serialization.json.Json

class WorkoutKit {
    private val json = Json { ignoreUnknownKeys = true; encodeDefaults = true }
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)

    fun greeting(name: String): String = "Hello, $name, from Kotlin ${KotlinVersion.CURRENT}"

    fun sample(): Workout = Workout(
        id = 7, name = "Leg day ✓", kind = Kind.STRENGTH,
        sets = listOf(WorkoutSet(5, 100.0), WorkoutSet(5, 102.5), WorkoutSet(3, 110.25)),
    )

    fun encode(workout: Workout): String = json.encodeToString(Workout.serializer(), workout)

    fun decode(text: String): Workout = json.decodeFromString(Workout.serializer(), text)

    @Throws(ValidationException::class)
    fun validate(workout: Workout): Outcome {
        if (workout.sets.isEmpty()) throw ValidationException("workout ${workout.id} has no sets")
        if (workout.sets.any { it.reps <= 0 }) return Outcome.Failure(422, "non-positive reps")
        return Outcome.Success("${workout.name}: ${workout.volume} kg")
    }

    fun classify(code: Int): Outcome = when {
        code in 200..299 -> Outcome.Success("ok $code")
        code == 102 -> Outcome.Pending
        else -> Outcome.Failure(code, "status $code")
    }

    fun kinds(): List<Kind> = Kind.entries

    fun volumes(workouts: List<Workout>): Map<String, Double> = workouts.associate { it.name to it.volume }

    fun longSum(values: List<Long>): Long = values.sum()

    /** Coroutines on Dispatchers.Default: n parallel jobs, joined. */
    suspend fun parallelSum(n: Int): Long = withContext(Dispatchers.Default) {
        (1..n).map { i -> async { delay(1); i.toLong() * i } }.awaitAll().sum()
    }

    /** A timeout inside a suspend function: the cancellation's message. */
    suspend fun timeoutMessage(): String = try {
        withTimeout(20) { delay(5_000); "not reached" }
    } catch (e: Exception) {
        "${e::class.simpleName}: ${e.message}"
    }

    @Throws(ValidationException::class, kotlin.coroutines.cancellation.CancellationException::class)
    suspend fun failingAsync(reason: String): Int {
        delay(1)
        throw ValidationException(reason)
    }

    /** A flow collected on a background dispatcher, each value reported to a Swift listener. */
    fun watch(n: Int, listener: Listener) {
        scope.launch {
            val total = flow { for (i in 1..n) emit(i) }
                .map { it * 10 }
                .onEach { listener.onValue(it) }
                .fold(0) { acc, v -> acc + v }
            listener.onDone(total)
        }
    }
}

/** A top-level function (an Objective-C class method of <File>Kt). */
fun describeKind(kind: Kind): String = "${kind.name.lowercase()}#${kind.ordinal}"
