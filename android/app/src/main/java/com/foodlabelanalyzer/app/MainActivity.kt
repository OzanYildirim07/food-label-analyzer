package com.foodlabelanalyzer.app

import android.net.Uri
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation.NavType
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.rememberNavController
import androidx.navigation.navArgument
import com.foodlabelanalyzer.app.data.remote.ApiClient
import com.foodlabelanalyzer.app.ui.AppViewModel
import com.foodlabelanalyzer.app.ui.ImageSlot
import com.foodlabelanalyzer.app.ui.screens.CameraScreen
import com.foodlabelanalyzer.app.ui.screens.CropScreen
import com.foodlabelanalyzer.app.ui.screens.HomeScreen
import com.foodlabelanalyzer.app.ui.screens.LoadingScreen
import com.foodlabelanalyzer.app.ui.screens.ProfileEditorScreen
import com.foodlabelanalyzer.app.ui.screens.ProfilePickerScreen
import com.foodlabelanalyzer.app.ui.screens.ResultScreen
import com.foodlabelanalyzer.app.ui.screens.ReviewScreen
import com.foodlabelanalyzer.app.ui.screens.ScanScreen
import com.foodlabelanalyzer.app.ui.theme.FoodLabelAnalyzerTheme

/**
 * Uygulamanın tek aktivitesi.
 * Ekran geçişleri Navigation Compose ile yönetilir; paylaşılan durum AppViewModel'de tutulur.
 */
class MainActivity : ComponentActivity() {

    private val mainHandler = Handler(Looper.getMainLooper())
    private val stopBackendRunnable = Runnable { stopBackend() }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent {
            FoodLabelAnalyzerTheme {
                FoodLabelApp()
            }
        }
    }

    override fun onStart() {
        super.onStart()
        mainHandler.removeCallbacks(stopBackendRunnable)
    }

    override fun onStop() {
        super.onStop()
        // Galeri gibi dış ekranlarda uzun kalmak backend'i erken kapatmasın diye gecikme.
        if (!isChangingConfigurations) {
            mainHandler.postDelayed(stopBackendRunnable, STOP_BACKEND_DELAY_MS)
        }
    }

    override fun onDestroy() {
        mainHandler.removeCallbacks(stopBackendRunnable)
        if (isFinishing) {
            stopBackend()
        }
        super.onDestroy()
    }

    /** Uygulama kapatılınca yalnızca yerel geliştirme backend'inin kapanmasını ister. */
    private fun stopBackend() {
        if (!isLocalDevelopmentUrl(BuildConfig.API_BASE_URL)) return
        Thread {
            runCatching { ApiClient.api.shutdownBackend().execute() }
        }.start()
    }

    companion object {
        private const val STOP_BACKEND_DELAY_MS = 60_000L

        private fun isLocalDevelopmentUrl(url: String): Boolean {
            val host = runCatching { Uri.parse(url).host?.lowercase() }.getOrNull()
                ?: return false
            return host == "10.0.2.2" ||
                host == "127.0.0.1" ||
                host == "localhost" ||
                host.startsWith("192.168.") ||
                host.startsWith("10.")
        }
    }
}

@Composable
private fun FoodLabelApp(appViewModel: AppViewModel = viewModel()) {
    val navController = rememberNavController()
    val context = LocalContext.current

    LaunchedEffect(Unit) {
        appViewModel.initProfileStore(context)
    }

    NavHost(
        navController = navController,
        startDestination = "profiles",
        modifier = Modifier.fillMaxSize()
    ) {
        composable("profiles") {
            ProfilePickerScreen(
                profiles = appViewModel.uiState.profiles,
                activeProfileId = appViewModel.uiState.activeProfile?.id,
                onSelectProfile = { profile ->
                    appViewModel.selectProfile(profile)
                    navController.navigate("home") {
                        launchSingleTop = true
                    }
                },
                onAddProfile = {
                    navController.navigate("profile_editor/new")
                },
                onEditProfile = { profile ->
                    navController.navigate("profile_editor/${profile.id}")
                },
                onContinueWithoutProfile = {
                    appViewModel.selectProfile(null)
                    navController.navigate("home") {
                        launchSingleTop = true
                    }
                }
            )
        }

        composable(
            route = "profile_editor/{profileId}",
            arguments = listOf(navArgument("profileId") { type = NavType.StringType })
        ) { entry ->
            val profileId = entry.arguments?.getString("profileId") ?: "new"
            val existing = if (profileId == "new") null else appViewModel.findProfileById(profileId)
            ProfileEditorScreen(
                existingProfile = existing,
                defaultColorIndex = appViewModel.uiState.profiles.size,
                onSave = { saved ->
                    val isNew = existing == null
                    appViewModel.saveProfile(saved, selectAfterSave = true)
                    if (isNew) {
                        navController.navigate("home") {
                            popUpTo("profiles") { inclusive = false }
                            launchSingleTop = true
                        }
                    } else {
                        navController.popBackStack()
                    }
                },
                onDelete = if (existing != null) {
                    { idToDelete ->
                        appViewModel.deleteProfile(idToDelete)
                        navController.popBackStack()
                    }
                } else null,
                onBack = { navController.popBackStack() }
            )
        }

        composable("home") {
            HomeScreen(
                activeProfile = appViewModel.uiState.activeProfile,
                savedProducts = appViewModel.uiState.savedProducts,
                onStartScan = { navController.navigate("scan") },
                onSwitchProfile = {
                    navController.navigate("profiles") {
                        popUpTo("profiles") { inclusive = false }
                        launchSingleTop = true
                    }
                },
                onEditActiveProfile = { profile ->
                    navController.navigate("profile_editor/${profile.id}")
                },
                onOpenSavedProduct = { product ->
                    appViewModel.openSavedProduct(product)
                    navController.navigate("result")
                },
                onDeleteSavedProduct = { productId ->
                    appViewModel.deleteSavedProduct(productId)
                }
            )
        }

        composable("scan") {
            ScanScreen(
                viewModel = appViewModel,
                onOpenCamera = { slot -> navController.navigate("camera/${slot.name}") },
                onOpenCrop = { slot -> navController.navigate("crop/${slot.name}") },
                onExtract = { navController.navigate("loading/ocr") },
                onBack = { navController.popBackStack() }
            )
        }

        composable(
            route = "camera/{slot}",
            arguments = listOf(navArgument("slot") { type = NavType.StringType })
        ) { entry ->
            val slotName = entry.arguments?.getString("slot") ?: ImageSlot.INGREDIENTS.name
            val slot = runCatching { ImageSlot.valueOf(slotName) }
                .getOrDefault(ImageSlot.INGREDIENTS)
            val cameraDestinationId = entry.destination.id
            CameraScreen(
                slot = slot,
                onCaptured = { file ->
                    appViewModel.setImage(slot, file)
                    navController.navigate("crop/${slot.name}") {
                        popUpTo(cameraDestinationId) { inclusive = true }
                    }
                },
                onBack = { navController.popBackStack() }
            )
        }

        composable(
            route = "crop/{slot}",
            arguments = listOf(navArgument("slot") { type = NavType.StringType })
        ) { entry ->
            val slotName = entry.arguments?.getString("slot") ?: ImageSlot.INGREDIENTS.name
            val slot = runCatching { ImageSlot.valueOf(slotName) }
                .getOrDefault(ImageSlot.INGREDIENTS)
            val sourceFile = when (slot) {
                ImageSlot.INGREDIENTS -> appViewModel.uiState.ingredientsImage
                ImageSlot.NUTRITION -> appViewModel.uiState.nutritionImage
            }
            if (sourceFile == null) {
                navController.popBackStack()
            } else {
                CropScreen(
                    sourceFile = sourceFile,
                    onCropped = { croppedFile ->
                        appViewModel.setImage(slot, croppedFile)
                        navController.popBackStack()
                    },
                    onUseOriginal = { navController.popBackStack() },
                    onBack = { navController.popBackStack() }
                )
            }
        }

        composable(
            route = "loading/{mode}",
            arguments = listOf(navArgument("mode") { type = NavType.StringType })
        ) { entry ->
            val mode = entry.arguments?.getString("mode") ?: "ocr"
            val loadingDestinationId = entry.destination.id
            LoadingScreen(
                mode = mode,
                viewModel = appViewModel,
                onOcrReady = {
                    navController.navigate("review") {
                        popUpTo(loadingDestinationId) { inclusive = true }
                    }
                },
                onAnalysisReady = {
                    navController.navigate("result") {
                        popUpTo(loadingDestinationId) { inclusive = true }
                    }
                },
                onBack = { navController.popBackStack() }
            )
        }

        composable("review") {
            ReviewScreen(
                viewModel = appViewModel,
                onBack = { navController.popBackStack() },
                onAnalyzeRequested = { navController.navigate("loading/analyze") }
            )
        }

        composable("result") {
            ResultScreen(
                viewModel = appViewModel,
                onEdit = { navController.popBackStack() },
                onNewScan = {
                    appViewModel.resetWorkspace()
                    navController.navigate("home") {
                        popUpTo("home") { inclusive = true }
                        launchSingleTop = true
                    }
                }
            )
        }
    }
}
