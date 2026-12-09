// KotlinKit probes computed in Kotlin (Apache-2.0): the Kotlin/Native runtime and libraries as compiled into the
// framework. Each value is JSON text; the Swift host prints it as `ORCHARD-PROBE {"k":"kotlin.<key>","v":<value>}`.
// Keys starting with "info." are recorded but not scored (host-dependent values).
package dev.orchard.kotlinkit

import kotlin.math.atan2
import kotlin.math.exp
import kotlin.math.hypot
import kotlin.math.ln
import kotlin.math.pow
import kotlin.math.roundToInt
import kotlin.math.sin
import kotlin.math.sqrt
import kotlin.random.Random
import kotlin.time.Duration
import kotlin.time.Duration.Companion.minutes
import kotlin.time.Duration.Companion.seconds
import kotlin.time.Instant
import kotlinx.datetime.DateTimeUnit
import kotlinx.datetime.LocalDate
import kotlinx.datetime.LocalDateTime
import kotlinx.datetime.TimeZone
import kotlinx.datetime.offsetAt
import kotlinx.datetime.plus
import kotlinx.datetime.toInstant
import kotlinx.datetime.toLocalDateTime
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

/** One probe: its key and its value as JSON text. */
class ProbeValue(val key: String, val json: String)

/** Probes collected in a list, or handed one by one to [sink] as they are computed (so that a probe that never returns
 *  leaves the ones before it printed, and names itself as the first one missing). */
class ProbeList(private val sink: ((ProbeValue) -> Unit)? = null) {
    val items = mutableListOf<ProbeValue>()

    fun put(key: String, value: JsonElement) {
        val v = ProbeValue(key, value.toString())
        if (sink != null) sink.invoke(v) else items += v
    }

    fun str(key: String, value: String?) = put(key, JsonPrimitive(value))
    fun strs(key: String, values: List<String>) = put(key, JsonArray(values.map { JsonPrimitive(it) }))

    /** A probe whose body may throw: the exception's class and message become the value. */
    fun run(key: String, body: () -> Any?) {
        try {
            put(key, element(body()))
        } catch (e: Throwable) {
            put(key, buildJsonObject { put("error", "${e::class.simpleName}: ${e.message}") })
        }
    }

    private fun element(v: Any?): JsonElement = when (v) {
        null -> JsonPrimitive(null as String?)
        is JsonElement -> v
        is Boolean -> JsonPrimitive(v)
        is Double -> if (v.isFinite()) JsonPrimitive(v) else JsonPrimitive(v.toString())
        is Float -> JsonPrimitive(v.toString())
        is Number -> JsonPrimitive(v)
        is Iterable<*> -> JsonArray(v.map { element(it) })
        else -> JsonPrimitive(v.toString())
    }
}

private fun thrown(body: () -> Any?): String = try {
    "no exception: ${body()}"
} catch (e: Throwable) {
    "${e::class.simpleName}: ${e.message}"
}

/** The probes every target computes the same way (common Kotlin). */
fun commonProbes(sink: ((ProbeValue) -> Unit)?): List<ProbeValue> {
    val p = ProbeList(sink)
    val kit = WorkoutKit()
    p.str("version", KotlinVersion.CURRENT.toString())

    // Numbers: Kotlin/Native's own formatting and arithmetic.
    p.run("double.toString") {
        listOf(0.1 + 0.2, 1e21, 1e-7, 1.0 / 3, -0.0, 100.0, 123456789.125, Double.MAX_VALUE, Double.MIN_VALUE,
            Double.NaN, Double.POSITIVE_INFINITY).map { it.toString() }
    }
    p.run("float.toString") { listOf(0.1f, 1.0f / 3, 16777217f, 3.4e38f).map { it.toString() } }
    p.run("int.edges") {
        listOf((Int.MIN_VALUE / -1).toString(), (Int.MAX_VALUE + 1).toString(), Long.MAX_VALUE.toString(),
            (-7 % 3).toString(), (-7).mod(3).toString(), Double.NaN.toInt().toString(), 1e20.toLong().toString(),
            (-1).toUInt().toString(), 255.toByte().toString(), 0xFFFF.toShort().toString())
    }
    p.run("math") {
        listOf(sqrt(2.0), sin(1.0), exp(1.0), ln(10.0), 2.0.pow(0.5), hypot(3.0, 4.0), atan2(1.0, -1.0))
            .map { it.toString() }
    }
    p.run("math.rounding") { listOf(2.5.roundToInt(), (-2.5).roundToInt(), 0.5.roundToInt(), 1.5.roundToInt()) }

    // Text: Unicode tables compiled into the runtime.
    p.run("string.case") {
        listOf("straße".uppercase(), "İSTANBUL".lowercase(), "ǆemal".uppercase(), "Ⅻ".lowercase(),
            "héllo wörld".split(" ").joinToString(" ") { w -> w.replaceFirstChar { it.titlecase() } })
    }
    p.run("string.lengths") { listOf("😀👍🏽".length, "é".length, "é".length, "日本語".length) }
    p.run("string.ops") {
        listOf("a,b,,c".split(",").toString(), "  trim\t ".trim(), "abc".padStart(6, '*'), "abc".reversed(),
            "kotlin".substringAfter("ot"), "x".repeat(3), "a-b-c".replace("-", "+"))
    }
    p.run("char.props") {
        listOf('ß'.isLetter(), '٣'.isDigit(), ' '.isWhitespace(), 'ǅ'.isTitleCase(), '€'.isLetterOrDigit())
    }
    p.run("char.mappings") {
        listOf('٣'.digitToIntOrNull().toString(), 'Σ'.lowercaseChar().toString(), 'ǆ'.titlecaseChar().toString(),
            'A'.category.name, '1'.category.name, '€'.category.name)
    }
    p.run("regex") {
        listOf(Regex("(\\d+)-(\\w+)").find("id 42-alpha")?.groupValues.toString(),
            Regex("[a-z]+", RegexOption.IGNORE_CASE).findAll("Ab cD ef").map { it.value }.toList().toString(),
            "a1b22c333".replace(Regex("\\d+")) { "<${it.value.length}>" },
            Regex("^\\p{L}+$").matches("Ünïcödé").toString())
    }

    // Hashes and collections: the runtime's algorithms. (Not Workout's hashCode: it includes its enum's, which is an
    // identity hash and differs in every launch, on a Mac too.)
    p.run("hashCode") {
        listOf("kotlin".hashCode(), listOf(1, 2, 3).hashCode(), setOf("a", "b").hashCode(), Pair(1, "x").hashCode(),
            3.14.hashCode(), kit.sample().sets.hashCode(), WorkoutSet(5, 100.0).hashCode(), Kind.CARDIO.name.hashCode())
    }
    p.run("hashMap.order") {
        val m = HashMap<String, Int>()
        for (k in listOf("delta", "alpha", "charlie", "bravo", "echo", "zulu", "kilo")) m[k] = k.length
        m.keys.toList()
    }
    p.run("hashSet.order") { HashSet(listOf(33, 1, 17, 1024, 5, 65, 3)).toList() }
    p.run("sort.stable") {
        listOf("bb" to 2, "a" to 1, "cc" to 2, "d" to 1, "ee" to 2).sortedBy { it.second }.map { it.first }
    }
    p.run("sort.caseInsensitive") { "b a C B".split(" ").sortedWith(String.CASE_INSENSITIVE_ORDER) }
    p.run("collections.ops") {
        listOf((1..10).chunked(3).toString(), (1..5).windowed(2).toString(),
            listOf("apple", "avocado", "banana").groupBy { it.first() }.toString())
    }
    p.run("random.seeded") {
        val r = Random(42)
        List(5) { r.nextInt(100) } + listOf(Random(7).nextLong().toInt())
    }

    // Exceptions: classes and messages of the runtime's own failures.
    p.run("exceptions") {
        listOf(thrown { listOf<Int>()[1] }, thrown { "x".toInt() }, thrown { check(false) { "boom" } },
            thrown { requireNotNull(null as String?) }, thrown { 1 / zero() }, thrown { (null as String?)!! },
            thrown { ("s" as Any) as Int }, thrown { emptyList<Int>().first() }, thrown { kit.decode("{") })
    }
    p.run("exceptions.validation") { thrown { kit.validate(kit.sample().copy(sets = emptyList())) } }
    p.run("throwable.stackTrace") { ValidationException("x").stackTraceToString().lines().first() }
    // Not scored: the frames below the first line, addresses and offsets taken out and source paths cut to the file's
    // name, to see whether Apple's runtime gives Kotlin frames of a static framework their file and line.
    p.run("info.throwable.stackTraceFrames") {
        ValidationException("x").stackTraceToString().lines().drop(1).take(8).map { line ->
            line.replace(Regex("0x[0-9a-fA-F]+"), "0x").replace(Regex("\\+ \\d+"), "+ n")
                .replace(Regex("\\((?:[^()]*/)?([^/()]+:\\d+(?::\\d+)?)\\)"), "($1)").trim()
        }
    }

    // The model and kotlinx.serialization.
    p.str("data.toString", kit.sample().toString())
    p.strs("sealed.toString", listOf(kit.classify(204), kit.classify(102), kit.classify(500)).map { it.toString() })
    p.str("data.copy", kit.sample().copy(name = "Copy", note = "n").toString())
    p.str("json.encode", kit.encode(kit.sample()))
    p.run("json.decode") {
        kit.decode("""{"id":3,"name":"Run","sets":[{"reps":1,"weightKg":0.0}],"kind":"CARDIO","extra":true}""").toString()
    }
    p.str("json.pretty", Json { prettyPrint = true }.encodeToString(WorkoutSet.serializer(), WorkoutSet(8, 42.5)))
    p.run("enum") { Kind.entries.map { describeKind(it) } + listOf(Kind.valueOf("MOBILITY").ordinal.toString()) }

    // kotlin.time and kotlinx-datetime.
    p.run("duration") {
        listOf(90.minutes.toString(), 1.5.seconds.toString(), Duration.parse("PT1H30M").inWholeMinutes.toString(),
            3661.seconds.toIsoString(), (-0.5).seconds.toString())
    }
    p.run("datetime") {
        val instant = Instant.fromEpochSeconds(1_700_000_000)
        val paris = TimeZone.of("Europe/Paris")
        listOf(instant.toString(), instant.toLocalDateTime(TimeZone.UTC).toString(),
            instant.toLocalDateTime(paris).toString(), paris.offsetAt(instant).toString(),
            LocalDate(2024, 2, 29).plus(1, DateTimeUnit.YEAR).toString(),
            LocalDateTime(2026, 3, 29, 2, 30).toInstant(paris).toString(),
            LocalDate(2026, 12, 6).dayOfWeek.toString())
    }
    p.run("datetime.zones") {
        listOf("America/New_York", "Asia/Kolkata", "Australia/Lord_Howe", "Pacific/Chatham").map {
            TimeZone.of(it).offsetAt(Instant.fromEpochSeconds(1_750_000_000)).toString()
        }
    }
    p.run("info.datetime.zoneCount") { TimeZone.availableZoneIds.size }
    p.run("string.builder") {
        buildString {
            append(1.5)
            append('|')
            append(42L)
            append('|')
            append(true)
            insert(0, "[")
            append("]")
        }
    }
    return p.items
}

private fun zero() = 0
