/*
 * orchard: lets the Kotlin Gradle plugin build Apple frameworks on a Linux host. Apache-2.0, part of orchard.
 *
 * The Kotlin Gradle plugin decides which Kotlin/Native targets a host can link with its own copy of
 * org.jetbrains.kotlin.konan.target.HostManager (from kotlin-native-utils), whose table gives a Linux host no Apple
 * target. `ios kotlin install VERSION` compiles that class from the Kotlin release's own source with one change: the
 * iOS targets in the Linux host's row. This Java agent swaps those classes in when a JVM (the Gradle daemon) loads
 * HostManager from a kotlin-native-utils jar of a version it has the patched classes for; everything else, and every
 * other version, is left untouched. The Kotlin/Native compiler itself is patched in its distribution by the same command.
 *
 * Agent argument: the directory holding <version>/org/jetbrains/kotlin/konan/target/HostManager*.class.
 */
package dev.orchard.kotlin;

import java.io.IOException;
import java.lang.instrument.ClassFileTransformer;
import java.lang.instrument.Instrumentation;
import java.net.URL;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.security.CodeSource;
import java.security.ProtectionDomain;
import java.util.jar.JarFile;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

public final class OrchardKotlinAgent implements ClassFileTransformer {
    private static final String PREFIX = "org/jetbrains/kotlin/konan/target/HostManager";
    private static final Pattern UTILS_JAR = Pattern.compile("kotlin-native-utils-([0-9][^/]*?)\\.jar$");
    private final Path root;
    private final boolean verbose = System.getenv("ORCHARD_KOTLIN_AGENT_VERBOSE") != null;

    private OrchardKotlinAgent(Path root) {
        this.root = root;
    }

    public static void premain(String args, Instrumentation instrumentation) {
        if (args == null || args.isEmpty()) {
            System.err.println("orchard kotlin agent: no patch directory given; not active");
            return;
        }
        instrumentation.addTransformer(new OrchardKotlinAgent(Paths.get(args)));
    }

    @Override
    public byte[] transform(ClassLoader loader, String name, Class<?> redefined, ProtectionDomain domain, byte[] bytes) {
        if (name == null || !name.startsWith(PREFIX) || domain == null) {
            return null;
        }
        String version = utilsVersion(domain.getCodeSource());
        if (version == null) {
            return null;  // the compiler's own jar (patched in its distribution), or any other copy: untouched
        }
        Path patched = root.resolve(version).resolve(name + ".class");
        if (!Files.isRegularFile(patched)) {
            if (name.equals(PREFIX)) {
                System.err.println("orchard kotlin agent: no Apple-on-Linux HostManager for Kotlin " + version
                        + " (ios kotlin install " + version + "); Apple targets stay disabled");
            }
            return null;
        }
        try {
            if (verbose && name.equals(PREFIX)) {
                System.err.println("orchard kotlin agent: HostManager of kotlin-native-utils " + version + " enables iOS targets");
            }
            return Files.readAllBytes(patched);
        } catch (IOException e) {
            System.err.println("orchard kotlin agent: cannot read " + patched + ": " + e);
            return null;
        }
    }

    /** The version of a kotlin-native-utils jar (its file name, else its manifest), or null for any other code source. */
    private static String utilsVersion(CodeSource source) {
        if (source == null || source.getLocation() == null) {
            return null;
        }
        URL location = source.getLocation();
        String path = location.getPath();
        Matcher m = UTILS_JAR.matcher(path);
        if (m.find()) {
            return m.group(1);
        }
        if (!path.endsWith(".jar") || !path.contains("kotlin-native-utils")) {
            return null;
        }
        try (JarFile jar = new JarFile(Paths.get(location.toURI()).toFile())) {
            String v = jar.getManifest() == null ? null : jar.getManifest().getMainAttributes().getValue("Implementation-Version");
            return v;
        } catch (Exception e) {
            return null;
        }
    }
}
