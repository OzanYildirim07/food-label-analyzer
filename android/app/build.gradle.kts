plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.android)
    alias(libs.plugins.kotlin.compose)
    alias(libs.plugins.kotlin.serialization)
}

val apiBaseUrl = (project.findProperty("API_BASE_URL") as String?)
    ?: "http://10.0.2.2:8000/api/v1/"

android {
    namespace = "com.foodlabelanalyzer.app"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.foodlabelanalyzer.app"
        minSdk = 24
        targetSdk = 35
        versionCode = 1
        versionName = "0.1.0"

        // Geliştirme sırasında emülatör üzerinden yerel FastAPI sunucusuna erişim adresi.
        // Fiziksel cihaz için gradle.properties veya -PAPI_BASE_URL ile değiştirilebilir.
        buildConfigField("String", "API_BASE_URL", "\"$apiBaseUrl\"")
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    kotlinOptions {
        jvmTarget = "17"
    }

    buildFeatures {
        compose = true
        buildConfig = true
    }
}

dependencies {
    implementation(libs.androidx.core.ktx)
    implementation(libs.androidx.lifecycle.runtime.ktx)
    implementation(libs.androidx.lifecycle.viewmodel.compose)
    implementation(libs.androidx.activity.compose)
    implementation(platform(libs.androidx.compose.bom))
    implementation(libs.androidx.ui)
    implementation(libs.androidx.ui.graphics)
    implementation(libs.androidx.ui.tooling.preview)
    implementation(libs.androidx.material3)
    implementation(libs.androidx.material.icons.extended)
    implementation(libs.androidx.navigation.compose)

    // CameraX (Aşama 6)
    implementation(libs.androidx.camera.core)
    implementation(libs.androidx.camera.camera2)
    implementation(libs.androidx.camera.lifecycle)
    implementation(libs.androidx.camera.view)

    // Retrofit / OkHttp (Aşama 6)
    implementation(libs.retrofit)
    implementation(libs.okhttp)
    implementation(libs.okhttp.logging)
    implementation(libs.kotlinx.serialization.json)
    implementation(libs.retrofit.kotlinx.serialization.converter)

    debugImplementation(libs.androidx.ui.tooling)
}

val startLocalBackend = tasks.register("startLocalBackend") {
    group = "verification"
    description = "Yerel FastAPI backend'i zaten çalışmıyorsa arka planda başlatır."
    doLast {
        if (project.findProperty("startLocalBackend")?.toString() == "false") {
            return@doLast
        }
        val osName = System.getProperty("os.name").lowercase()
        val backendScript = rootProject.projectDir.toPath()
            .resolve("../backend/scripts/start_local_backend.ps1")
            .normalize()
            .toFile()
        if (!osName.contains("win") || !backendScript.isFile) {
            return@doLast
        }
        val exitCode = ProcessBuilder(
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-WindowStyle",
            "Hidden",
            "-File",
            backendScript.absolutePath
        ).inheritIO().start().waitFor()
        if (exitCode != 0) {
            throw GradleException("Yerel backend başlatılamadı (çıkış kodu $exitCode).")
        }
    }
}

tasks.matching { it.name == "preBuild" }.configureEach {
    dependsOn(startLocalBackend)
}
