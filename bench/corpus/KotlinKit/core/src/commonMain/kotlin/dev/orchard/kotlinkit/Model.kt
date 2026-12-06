// KotlinKit: the Kotlin Multiplatform core of orchard's Kotlin corpus app (Apache-2.0).
// The model exercises what crosses into Swift through the Objective-C header: a serializable data class, an enum, a
// sealed hierarchy with a data object, an exception declared with @Throws, an interface Swift implements.
package dev.orchard.kotlinkit

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

@Serializable
enum class Kind { STRENGTH, CARDIO, MOBILITY }

@Serializable
data class WorkoutSet(val reps: Int, val weightKg: Double)

@Serializable
data class Workout(
    val id: Int,
    val name: String,
    val sets: List<WorkoutSet>,
    val kind: Kind = Kind.STRENGTH,
    @SerialName("note_text") val note: String? = null,
) {
    val volume: Double get() = sets.sumOf { it.reps * it.weightKg }
}

sealed class Outcome {
    data class Success(val value: String) : Outcome()
    data class Failure(val code: Int, val reason: String) : Outcome()
    data object Pending : Outcome()
}

class ValidationException(message: String) : IllegalArgumentException(message)

/** Implemented in Swift, called from Kotlin. */
interface Listener {
    fun onValue(value: Int)
    fun onDone(total: Int)
}

/** A Kotlin object (a singleton in Objective-C: `shared`). */
object Registry {
    private val names = mutableListOf<String>()
    fun register(name: String): Int {
        names += name
        return names.size
    }
    val count: Int get() = names.size
    fun reset() = names.clear()
}
