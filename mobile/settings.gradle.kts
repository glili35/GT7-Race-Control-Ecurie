// Projet mobile : le cœur (JVM pur, testable partout) et l'application Android.
// L'application n'est incluse que si un SDK Android est disponible.
pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}

dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        mavenCentral()
    }
}

rootProject.name = "race-control-mobile"
include(":core")

val localSdk = file("local.properties").takeIf { it.exists() }?.readLines()
    ?.any { it.trim().startsWith("sdk.dir=") } == true
if (localSdk || System.getenv("ANDROID_HOME") != null || System.getenv("ANDROID_SDK_ROOT") != null) {
    include(":app")
}
