plugins {
    id("com.android.application")
    kotlin("android")
    kotlin("plugin.compose")
}

// Une seule version pour le PC et le mobile : celle du logiciel (racecontrol/__init__.py).
val appVersion: String = Regex("__version__\\s*=\\s*\"([0-9]+\\.[0-9]+\\.[0-9]+)\"")
    .find(rootProject.file("../racecontrol/__init__.py").readText())!!.groupValues[1]
val (major, minor, patch) = appVersion.split('.').map(String::toInt)

// Clé d'envoi Play Store : uniquement depuis l'environnement (secrets CI), jamais dans le dépôt.
val uploadKeystore: String? = System.getenv("GT7RC_UPLOAD_KEYSTORE")?.takeIf { it.isNotBlank() }

android {
    namespace = "io.github.glili35.racecontrol.pilote"
    compileSdk = 36

    defaultConfig {
        applicationId = "io.github.glili35.racecontrol.pilote"
        minSdk = 26
        targetSdk = 36
        versionCode = major * 10_000 + minor * 100 + patch
        versionName = appVersion
    }

    signingConfigs {
        if (uploadKeystore != null) {
            create("upload") {
                storeFile = file(uploadKeystore)
                storePassword = System.getenv("GT7RC_UPLOAD_STORE_PASSWORD")
                keyAlias = System.getenv("GT7RC_UPLOAD_KEY_ALIAS")
                keyPassword = System.getenv("GT7RC_UPLOAD_KEY_PASSWORD")
            }
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
            if (uploadKeystore != null) signingConfig = signingConfigs.getByName("upload")
        }
        debug {
            applicationIdSuffix = ".debug"
            versionNameSuffix = "-debug"
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    buildFeatures {
        compose = true
        buildConfig = false
    }

    packaging {
        resources.excludes += setOf("META-INF/{AL2.0,LGPL2.1}", "META-INF/*.kotlin_module")
    }

    testOptions {
        unitTests.isIncludeAndroidResources = true
    }

    lint {
        abortOnError = true
        warningsAsErrors = false
        // Les montées de version des bibliothèques se font avec celle du plugin Android.
        disable += setOf("GradleDependency", "NewerVersionAvailable")
    }
}

kotlin {
    compilerOptions {
        jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17)
    }
}

dependencies {
    implementation(project(":core"))
    implementation(platform("androidx.compose:compose-bom:2025.12.01"))
    implementation("androidx.compose.material3:material3")
    implementation("androidx.compose.ui:ui")
    implementation("androidx.compose.ui:ui-tooling-preview")
    debugImplementation("androidx.compose.ui:ui-tooling")
    implementation("androidx.activity:activity-compose:1.12.2")
    implementation("androidx.core:core-ktx:1.17.0")
    implementation("androidx.lifecycle:lifecycle-runtime-compose:2.10.0")

    // Rendu des écrans sur la JVM (captures de contrôle, sans émulateur).
    testImplementation("junit:junit:4.13.2")
    testImplementation("org.robolectric:robolectric:4.16")
    testImplementation("androidx.compose.ui:ui-test-junit4")
    debugImplementation("androidx.compose.ui:ui-test-manifest")
}
