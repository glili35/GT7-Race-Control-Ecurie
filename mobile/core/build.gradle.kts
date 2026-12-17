plugins {
    kotlin("jvm")
    application
}

java {
    sourceCompatibility = JavaVersion.VERSION_17
    targetCompatibility = JavaVersion.VERSION_17
}

kotlin {
    compilerOptions {
        jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17)
    }
}

dependencies {
    implementation("com.squareup.okhttp3:okhttp:4.12.0")
    testImplementation(kotlin("test"))
}

application {
    // Client en ligne de commande pour le contrôle d'interopérabilité avec le PC.
    mainClass.set("io.github.glili35.racecontrol.core.InteropCliKt")
}

tasks.test {
    useJUnitPlatform()
}
