package com.kotibot.keyclient

import android.Manifest
import android.annotation.SuppressLint
import android.app.Activity
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.content.res.Configuration
import android.net.ConnectivityManager
import androidx.core.net.toUri
import android.os.Build
import android.os.Bundle
import android.os.CombinedVibration
import android.os.PowerManager
import android.os.VibrationAttributes
import android.os.VibrationEffect
import android.os.Vibrator
import android.os.VibratorManager
import android.provider.Settings
import android.view.View
import android.view.ViewGroup
import android.widget.FrameLayout
import androidx.swiperefreshlayout.widget.SwipeRefreshLayout
import android.webkit.CookieManager
import android.webkit.JavascriptInterface
import android.webkit.PermissionRequest
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusDirection
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.content.ContextCompat
import androidx.core.content.pm.PackageInfoCompat
import androidx.core.content.edit
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat
import androidx.webkit.WebViewCompat
import androidx.webkit.WebViewFeature
import com.kotibot.keyclient.ui.theme.kotiBotColors
import com.kotibot.keyclient.ui.theme.kotiBotTheme
import java.net.Inet4Address
import java.net.NetworkInterface
import kotlin.time.Duration.Companion.seconds
import kotlinx.coroutines.delay

private const val TAG = "KotiBotMain"
private const val PREFS_NAME = "system_prefs"
private const val KOTIBOT_URL = "https://kotibot.app"
private const val DASHBOARD_ROOM_ORDER_KEY = "dashboardRoomOrder"
private const val CONTROLS_ROOM_ORDER_KEY = "dashboardControlsRoomOrder"
private const val MONITORS_ROOM_ORDER_KEY = "dashboardMonitorsRoomOrder"
private const val WEB_STORAGE_PREFIX = "web_storage_"

@SuppressLint("HardwareIds")
private fun keyClientDeviceID(context: Context): String {
    val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
    val serverID = prefs.getString("serverDeviceID", "")?.trim().orEmpty()

    if (serverID.isNotBlank()) return serverID

    return Settings.Secure.getString(context.contentResolver, Settings.Secure.ANDROID_ID) ?: "unknown"
}

private fun isSystemLightMode(context: Context): Boolean {
    val nightMode = context.resources.configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK
    return nightMode != Configuration.UI_MODE_NIGHT_YES
}

private fun applySystemBarTheme(activity: Activity, lightMode: Boolean) {
    val backgroundColor = if (lightMode) {
        android.graphics.Color.rgb(247, 248, 246)
    } else {
        android.graphics.Color.rgb(12, 15, 14)
    }

    val window = activity.window
    window.decorView.setBackgroundColor(backgroundColor)
    WindowCompat.setDecorFitsSystemWindows(window, true)

    WindowInsetsControllerCompat(window, window.decorView).apply {
        isAppearanceLightStatusBars = lightMode
        isAppearanceLightNavigationBars = lightMode
    }
}

private fun appVersionLabel(context: Context): String {
    return runCatching {
        val packageInfo = context.packageManager.getPackageInfo(context.packageName, 0)
        val versionName = packageInfo.versionName ?: "unknown"
        val versionCode = PackageInfoCompat.getLongVersionCode(packageInfo)

        "$versionName ($versionCode)"
    }.getOrDefault("unknown")
}

@Volatile
private var lastPowerToggleHapticAt = 0L

private fun performNativePowerToggleHaptic(context: Context, pattern: String) {
    val cleanPattern = pattern.trim().lowercase()
    val mode = when (cleanPattern) {
        "off" -> "off"
        "unknown", "unk", "no", "error" -> "unknown"
        else -> "on"
    }

    val now = System.currentTimeMillis()

    if (now - lastPowerToggleHapticAt < 160L) {
        return
    }

    lastPowerToggleHapticAt = now

    val appContext = context.applicationContext
    val handler = android.os.Handler(android.os.Looper.getMainLooper())

    fun vibratePulse(amplitude: Int, durationMs: Long) {
        if (ContextCompat.checkSelfPermission(appContext, Manifest.permission.VIBRATE) != PackageManager.PERMISSION_GRANTED) {
            return
        }

        val effect = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            VibrationEffect.createOneShot(durationMs, amplitude)
        } else {
            null
        }

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S && effect != null) {
            val manager = appContext.getSystemService(Context.VIBRATOR_MANAGER_SERVICE) as? VibratorManager
                ?: return

            if (!manager.defaultVibrator.hasVibrator()) {
                return
            }

            val attributes = VibrationAttributes.Builder()
                .setUsage(VibrationAttributes.USAGE_ALARM)
                .build()

            manager.vibrate(
                CombinedVibration.createParallel(effect),
                attributes
            )

            return
        }

        val vibrator = appContext.getSystemService(Vibrator::class.java)
            ?: return

        if (!vibrator.hasVibrator()) {
            return
        }

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O && effect != null) {
            vibrator.vibrate(effect)
        } else {
            @Suppress("DEPRECATION")
            vibrator.vibrate(durationMs)
        }
    }

    fun postPulse(delayMs: Long, amplitude: Int, durationMs: Long) {
        handler.postDelayed({
            vibratePulse(amplitude, durationMs)
        }, delayMs)
    }

    handler.post {
        when (mode) {
            "off" -> {
                vibratePulse(255, 90L)
                postPulse(115L, 191, 72L)
            }

            "unknown" -> {
                vibratePulse(230, 32L)
                postPulse(55L, 170, 28L)
                postPulse(155L, 230, 32L)
                postPulse(210L, 170, 28L)
            }

            else -> {
                vibratePulse(191, 72L)
                postPulse(115L, 255, 90L)
            }
        }
    }
}

class MainActivity : ComponentActivity() {

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        (getSystemService(NOTIFICATION_SERVICE) as? android.app.NotificationManager)?.cancelAll()

        val prefs = getSharedPreferences(PREFS_NAME, MODE_PRIVATE)
        if (!prefs.contains("clientRole")) {
            prefs.edit {
                putString("clientRole", "waiting")
            }
        }

        AppLogger.init(this)
        AppLogger.i(TAG, "Application started, version: ${appVersionLabel(this)}")

        WindowCompat.getInsetsController(window, window.decorView)
            .show(WindowInsetsCompat.Type.systemBars())
        WindowCompat.setDecorFitsSystemWindows(window, true)
        applySystemBarTheme(this, isSystemLightMode(this))

        setContent {
            kotiBotTheme {
                MainController()
            }
        }
    }
}

class KotiBotWebStorageBridge(
    context: Context,
    private val onThemeModeChanged: (Boolean) -> Unit = {},
    private val onPullToRefreshEnabledChanged: (Boolean) -> Unit = {}
) {
    private val appContext = context.applicationContext
    private val prefs = appContext.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)

    @Suppress("unused")
    @JavascriptInterface
    fun getItem(key: String): String? {
        return prefs.getString(WEB_STORAGE_PREFIX + key, null)
    }

    @Suppress("unused")
    @JavascriptInterface
    fun setItem(key: String, value: String) {
        prefs.edit {
            putString(WEB_STORAGE_PREFIX + key, value)
        }
    }

    @Suppress("unused")
    @JavascriptInterface
    fun removeItem(key: String) {
        prefs.edit {
            remove(WEB_STORAGE_PREFIX + key)
        }
    }

    @Suppress("unused")
    @JavascriptInterface
    fun getDeviceID(): String {
        return keyClientDeviceID(appContext)
    }

    @Suppress("unused")
    @JavascriptInterface
    fun getSystemThemeMode(): String {
        return if (isSystemLightMode(appContext)) "light" else "dark"
    }

    @Suppress("unused")
    @JavascriptInterface
    fun setThemeMode(mode: String) {
        val cleanMode = mode.trim().lowercase()

        if (cleanMode != "dark" && cleanMode != "light") {
            return
        }

        android.os.Handler(android.os.Looper.getMainLooper()).post {
            onThemeModeChanged(cleanMode == "light")
        }
    }

    @Suppress("unused")
    @JavascriptInterface
    fun setPullToRefreshEnabled(enabled: Boolean) {
        android.os.Handler(android.os.Looper.getMainLooper()).post {
            onPullToRefreshEnabledChanged(enabled)
        }
    }

    @Suppress("unused")
    @JavascriptInterface
    fun performPowerToggleHaptic() {
        performNativePowerToggleHaptic(appContext, "on")
    }

    @Suppress("unused")
    @JavascriptInterface
    fun performPowerToggleHapticPattern(pattern: String) {
        performNativePowerToggleHaptic(appContext, pattern)
    }

    @Suppress("unused")
    @JavascriptInterface
    fun performTapoControlHaptic() {
        performNativePowerToggleHaptic(appContext, "on")
    }

    @Suppress("unused")
    @JavascriptInterface
    fun performTapoControlHapticPattern(pattern: String) {
        performNativePowerToggleHaptic(appContext, pattern)
    }


}

private fun kotibotDocumentStartScript(): String {
    return """
        (() => {
          if (window.__kotiBotAndroidStorageInstalled) return;
          window.__kotiBotAndroidStorageInstalled = true;

          window.KOTIBOT_ANDROID_KEY_CLIENT = true;
          localStorage.setItem("kotibotAndroidKeyClientApp", "1");

          if (typeof window.dashboardViewerIsAndroidKeyClientApp !== "function") {
            window.dashboardViewerIsAndroidKeyClientApp = () => true;
          }

          const nativeStorage = window.KotiBotAndroidStorage;
          if (!nativeStorage) return;

          const nativeStorageKeys = new Set([
            "$DASHBOARD_ROOM_ORDER_KEY",
            "$CONTROLS_ROOM_ORDER_KEY",
            "$MONITORS_ROOM_ORDER_KEY"
          ]);

          try {
            const deviceID = String(nativeStorage.getDeviceID() || "").trim();

            if (deviceID) {
              window.KOTIBOT_DEVICE_ID = deviceID;
              localStorage.setItem("kotibotDashboardDeviceID", deviceID);
              localStorage.setItem("kotibotDeviceID", deviceID);
            }
          } catch (_) {
          }

          const cleanAndroidThemeMode = (value) => {
            return String(value || "").trim().toLowerCase() === "light"
              ? "light"
              : "dark";
          };

          const androidSystemTheme = (() => {
            try {
              return cleanAndroidThemeMode(nativeStorage.getSystemThemeMode());
            } catch (_) {
              return "dark";
            }
          })();

          window.KOTIBOT_ANDROID_SYSTEM_THEME = androidSystemTheme;
          window.KOTIBOT_DASHBOARD_THEME_MODE = androidSystemTheme;

          try {
            localStorage.setItem("dashboardSystemTheme", androidSystemTheme);
            localStorage.setItem("dashboardThemeMode", androidSystemTheme);
            localStorage.setItem("dashboardColorMode", androidSystemTheme);
          } catch (_) {
          }

          const applyAndroidSystemBars = () => {
            try {
              nativeStorage.setThemeMode(androidSystemTheme);
            } catch (_) {
            }
          };

          window.kotibotApplyAndroidSystemBars = applyAndroidSystemBars;
          applyAndroidSystemBars();

          const syncPullToRefresh = () => {
            try {
              const modalOpen = document.body?.classList.contains("modal-open") === true;
              nativeStorage.setPullToRefreshEnabled(!modalOpen);
            } catch (_) {
            }
          };

          const observeModalState = () => {
            if (!document.body) return;

            new MutationObserver(syncPullToRefresh).observe(document.body, {
              attributes: true,
              attributeFilter: ["class"]
            });

            syncPullToRefresh();
          };

          if (document.body) {
            observeModalState();
          } else {
            document.addEventListener("DOMContentLoaded", observeModalState, { once: true });
          }

          if (!window.__kotiBotPowerToggleHapticsInstalled) {
            window.__kotiBotPowerToggleHapticsInstalled = true;
            window.__kotiBotTapoControlHapticsInstalled = true;

            const classTextFor = (node) => {
              if (!node) return "";

              return String(
                node.className && node.className.baseVal
                  ? node.className.baseVal
                  : node.className || ""
              ).toLowerCase();
            };

            const hasClass = (node, className) => {
              if (!node) return false;
              if (node.classList && node.classList.contains(className)) return true;

              return classTextFor(node).split(/\s+/).includes(className);
            };

            const getAttr = (node, name) => {
              if (!node || !node.getAttribute) return "";

              return String(node.getAttribute(name) || "").trim().toLowerCase();
            };

            const findPowerToggleHapticTarget = (target) => {
              if (!target || !target.closest) return null;

              const button = target.closest(".power-toggle");
              if (!button || !document.contains(button)) return null;
              if (button.disabled || getAttr(button, "aria-disabled") === "true") return null;

              return button;
            };

            const hapticPatternFor = (button) => {
              if (!button) return "on";

              const stateValues = [
                getAttr(button, "data-power-state"),
                getAttr(button, "data-tapo-power-state"),
                getAttr(button, "aria-pressed"),
                getAttr(button, "aria-checked")
              ].filter(Boolean);

              const isUnknown =
                hasClass(button, "unknown") ||
                hasClass(button, "unk") ||
                stateValues.some(value => value === "unknown" || value === "unk");

              if (isUnknown) return "unknown";

              const currentlyOn =
                hasClass(button, "active") ||
                hasClass(button, "selected") ||
                hasClass(button, "is-on") ||
                hasClass(button, "on-state") ||
                stateValues.some(value => value === "on" || value === "true" || value === "1");

              return currentlyOn ? "off" : "on";
            };

            const performNativePowerToggleHaptic = (pattern) => {
              try {
                nativeStorage.performPowerToggleHapticPattern(pattern);
                return;
              } catch (_) {
              }

              try {
                nativeStorage.performTapoControlHapticPattern(pattern);
                return;
              } catch (_) {
              }

              try {
                nativeStorage.performPowerToggleHaptic();
                return;
              } catch (_) {
              }

              try {
                nativeStorage.performTapoControlHaptic();
              } catch (_) {
              }
            };

            let lastPowerToggleHapticAt = 0;

            const performPowerToggleHaptic = (event) => {
              const button = findPowerToggleHapticTarget(event.target);
              if (!button) return;

              const now = Date.now();
              if (now - lastPowerToggleHapticAt < 260) return;
              lastPowerToggleHapticAt = now;

              performNativePowerToggleHaptic(hapticPatternFor(button));
            };

            document.addEventListener("pointerdown", performPowerToggleHaptic, true);

            document.addEventListener("click", (event) => {
              if (event.detail !== 0 && window.PointerEvent) return;

              performPowerToggleHaptic(event);
            }, true);
          }

          document.addEventListener("DOMContentLoaded", () => {
            try {
              window.applyDashboardSystemTheme?.();
            } catch (_) {
            }

            applyAndroidSystemBars();
          }, { once: true });

          const realGetItem = Storage.prototype.getItem;
          const realSetItem = Storage.prototype.setItem;
          const realRemoveItem = Storage.prototype.removeItem;

          Storage.prototype.getItem = function(key) {
            if (nativeStorageKeys.has(key)) {
              const value = nativeStorage.getItem(key);

              if (value !== null && value !== undefined) {
                return value;
              }
            }

            return realGetItem.call(this, key);
          };

          Storage.prototype.setItem = function(key, value) {
            if (nativeStorageKeys.has(key)) {
              nativeStorage.setItem(key, String(value));
            }

            return realSetItem.call(this, key, value);
          };

          Storage.prototype.removeItem = function(key) {
            if (nativeStorageKeys.has(key)) {
              nativeStorage.removeItem(key);
            }

            return realRemoveItem.call(this, key);
          };

          document.addEventListener("DOMContentLoaded", () => {
            const username = document.querySelector(
              'input[name="username"], input[name="email"], input[type="email"], input[autocomplete="username"]'
            );
            const password = document.querySelector('input[type="password"]');

            if (username && !username.getAttribute("autocomplete")) {
              username.setAttribute("autocomplete", "username");
            }

            if (password && !password.getAttribute("autocomplete")) {
              password.setAttribute("autocomplete", "current-password");
            }
          }, { once: true });
        })();
    """.trimIndent()
}

@Composable
fun MainController() {
    val context = LocalContext.current
    val prefs = remember { context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE) }
    var clientRole by remember { mutableStateOf(prefs.getString("clientRole", "waiting") ?: "waiting") }
    var isConfigured by remember { mutableStateOf(prefs.getBoolean("isConfigured", false)) }

    LaunchedEffect(isConfigured) {
        if (isConfigured) {
            requestBatteryOptimizationBypass(context)
        }
    }

    val permissionLauncher = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions()
    ) {
        val permissions = keyClientPermissions()

        if (hasAllPermissions(context, permissions)) {
            ContextCompat.startForegroundService(
                context,
                Intent(context, HandshakeService::class.java)
            )
        }
    }

    var lightMode by remember { mutableStateOf(isSystemLightMode(context)) }
    val systemBarBackground = if (lightMode) {
        Color(0xFFF7F8F6)
    } else {
        Color(0xFF0C0F0E)
    }

    LaunchedEffect(lightMode) {
        (context as? Activity)?.let { activity ->
            applySystemBarTheme(activity, lightMode)
        }
    }

    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(systemBarBackground)
            .safeDrawingPadding()
    ) {
        if (!isConfigured) {
            SetupScreen { serverUrl ->
                val defaultName = "KotiBot Device"

                prefs.edit {
                    putString("clientName", defaultName)
                    putString("requestedClientName", defaultName)
                    putString("requestedClientRole", "key")
                    putString("zoneName", "")
                    putString("clientRole", "waiting")
                    putString("serverIp", serverUrl)
                    putBoolean("isConfigured", true)
                }

                clientRole = "waiting"
                isConfigured = true
                AppLogger.updateConfig(context)
            }
        } else {
            LaunchedEffect(clientRole) {
                val permissions = keyClientPermissions()

                if (!hasAllPermissions(context, permissions)) {
                    permissionLauncher.launch(permissions)
                    return@LaunchedEffect
                }

                val handshakeIntent = Intent(context, HandshakeService::class.java)
                val keyIntent = Intent(context, KeyPresenceService::class.java)

                if (clientRole == "key") {
                    context.stopService(handshakeIntent)
                    ContextCompat.startForegroundService(context, keyIntent)
                } else {
                    context.stopService(keyIntent)
                    ContextCompat.startForegroundService(context, handshakeIntent)
                }
            }

            KeyClientWebView(
                clientRole = clientRole,
                onThemeModeChanged = { newLightMode ->
                    lightMode = newLightMode

                    (context as? Activity)?.let { activity ->
                        applySystemBarTheme(activity, newLightMode)
                    }
                }
            )

            LaunchedEffect(Unit) {
                while (true) {
                    val newRole = prefs.getString("clientRole", "waiting") ?: "waiting"
                    if (newRole != clientRole) clientRole = newRole
                    AppLogger.updateConfig(context)
                    delay(2.seconds)
                }
            }
        }
    }
}

@Composable
fun SetupScreen(
    onConnectRequested: (serverUrl: String) -> Unit
) {
    var serverInput by remember { mutableStateOf("kotibot.lan") }
    val serverHost = serverInput.trim()
        .lowercase()
        .removePrefix("https://")
        .removeSuffix("/")
    val validServer =
        serverHost.matches(Regex("[a-z0-9]([a-z0-9.-]*[a-z0-9])?"))

    val scrollState = rememberScrollState()

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(kotiBotColors.Background)
            .verticalScroll(scrollState)
            .padding(horizontal = 8.dp, vertical = 32.dp),
        horizontalAlignment = Alignment.CenterHorizontally
    ) {
        Text(
            text = "KotiBot Key Setup",
            color = kotiBotColors.Mint,
            style = MaterialTheme.typography.headlineMedium
        )

        Spacer(Modifier.height(32.dp))

        Column(modifier = Modifier.width(280.dp)) {
            Text(
                text = "Server",
                color = kotiBotColors.TextSubdued,
                fontSize = 14.sp,
                modifier = Modifier.padding(bottom = 6.dp)
            )

            TextField(
                value = serverInput,
                onValueChange = { serverInput = it },
                modifier = Modifier.fillMaxWidth(),
                textStyle = TextStyle(
                    color = Color.White,
                    fontSize = 18.sp,
                    textAlign = TextAlign.Center
                ),
                keyboardOptions = KeyboardOptions(
                    keyboardType = KeyboardType.Uri,
                    imeAction = ImeAction.Done
                ),
                singleLine = true,
                colors = TextFieldDefaults.colors(
                    focusedContainerColor = kotiBotColors.Background2,
                    unfocusedContainerColor = kotiBotColors.Background2,
                    cursorColor = kotiBotColors.Mint,
                    focusedIndicatorColor = kotiBotColors.Mint,
                    unfocusedIndicatorColor = Color.Transparent
                )
            )
        }

        Spacer(Modifier.height(32.dp))

        Button(
            onClick = { onConnectRequested("https://$serverHost") },
            enabled = validServer,
            colors = ButtonDefaults.buttonColors(
                containerColor = kotiBotColors.Mint,
                contentColor = Color.Black
            )
        ) {
            Text("Connect KotiBot Key")
        }
    }
}

@Composable
fun KeyClientWebView(
    clientRole: String,
    onThemeModeChanged: (Boolean) -> Unit
) {
    val context = LocalContext.current
    var webViewRef by remember { mutableStateOf<WebView?>(null) }
    var initialLoadStarted by remember { mutableStateOf(false) }

    LaunchedEffect(clientRole, webViewRef) {
        val webView = webViewRef ?: return@LaunchedEffect
        val isKeyClient = clientRole.trim().lowercase() == "key"

        if (isKeyClient) {
            NetworkClient.requestKeyClientDashboardSession(
                context,
                keyClientDeviceID(context)
            )
        }

        if (!initialLoadStarted) {
            initialLoadStarted = true
            webView.loadUrl(KOTIBOT_URL)
        } else if (isKeyClient) {
            webView.reload()
        }
    }

    AndroidView(
        modifier = Modifier.fillMaxSize(),
        factory = { context ->
            val swipeRefresh = SwipeRefreshLayout(context)
            val webFrame = FrameLayout(context)
            val webView = WebView(context)
            val cookieManager = CookieManager.getInstance()

            webViewRef = webView

            cookieManager.setAcceptCookie(true)
            cookieManager.setAcceptThirdPartyCookies(webView, true)

            webView.layoutParams = ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT
            )

            webView.addJavascriptInterface(
                KotiBotWebStorageBridge(
                    context = context,
                    onThemeModeChanged = onThemeModeChanged,
                    onPullToRefreshEnabledChanged = { enabled ->
                        swipeRefresh.isEnabled = enabled

                        if (!enabled) {
                            swipeRefresh.isRefreshing = false
                        }
                    }
                ),
                "KotiBotAndroidStorage"
            )

            val hasDocumentStartScript =
                WebViewFeature.isFeatureSupported(WebViewFeature.DOCUMENT_START_SCRIPT)

            if (hasDocumentStartScript) {
                WebViewCompat.addDocumentStartJavaScript(
                    webView,
                    kotibotDocumentStartScript(),
                    setOf(KOTIBOT_URL)
                )
            }

            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                webView.importantForAutofill = View.IMPORTANT_FOR_AUTOFILL_YES
                webView.setAutofillHints(
                    View.AUTOFILL_HINT_USERNAME,
                    View.AUTOFILL_HINT_PASSWORD
                )
            }

            webView.isSaveEnabled = true
            webView.isFocusable = true
            webView.isFocusableInTouchMode = true

            webView.setOnTouchListener { view, _ ->
                view.requestFocus()
                false
            }

            webView.webChromeClient = object : WebChromeClient() {
                override fun onPermissionRequest(request: PermissionRequest?) {
                    if (request == null) return

                    val appContext = context.applicationContext

                    android.os.Handler(android.os.Looper.getMainLooper()).post {
                        val origin = request.origin
                        val allowedOrigin =
                            origin?.scheme == "https" &&
                                    origin.host.equals("kotibot.app", ignoreCase = true)

                        val grantedResources = request.resources
                            .filter { it == PermissionRequest.RESOURCE_AUDIO_CAPTURE }
                            .toTypedArray()

                        val hasMicPermission = ContextCompat.checkSelfPermission(
                            appContext,
                            Manifest.permission.RECORD_AUDIO
                        ) == PackageManager.PERMISSION_GRANTED

                        if (!allowedOrigin || grantedResources.isEmpty() || !hasMicPermission) {
                            request.deny()
                            return@post
                        }

                        request.grant(grantedResources)
                    }
                }
            }

            webView.webViewClient = object : WebViewClient() {
                override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                    val uri = request.url
                    val scheme = uri.scheme?.lowercase().orEmpty()
                    val host = uri.host?.lowercase().orEmpty()

                    return scheme != "https" || host != "kotibot.app"
                }

                override fun onPageFinished(view: WebView, url: String) {
                    super.onPageFinished(view, url)

                    if (!hasDocumentStartScript) {
                        view.evaluateJavascript(kotibotDocumentStartScript(), null)
                    }

                    cookieManager.flush()
                    swipeRefresh.isRefreshing = false
                }
            }

            webView.settings.apply {
                javaScriptEnabled = true
                domStorageEnabled = true
                mediaPlaybackRequiresUserGesture = false
                cacheMode = WebSettings.LOAD_DEFAULT
                loadWithOverviewMode = false
                useWideViewPort = false
                builtInZoomControls = false
                displayZoomControls = false
                setSupportZoom(false)
                textZoom = 100
                defaultFontSize = 16
                defaultFixedFontSize = 16
            }

            webView.isVerticalScrollBarEnabled = true
            webView.isHorizontalScrollBarEnabled = false
            webView.overScrollMode = WebView.OVER_SCROLL_NEVER

            swipeRefresh.layoutParams = ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT
            )

            webFrame.layoutParams = ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT
            )

            swipeRefresh.setBackgroundColor(android.graphics.Color.rgb(12, 15, 14))
            webView.setBackgroundColor(android.graphics.Color.rgb(12, 15, 14))

            swipeRefresh.setOnChildScrollUpCallback { _, _ ->
                webView.scrollY > 0
            }

            swipeRefresh.setOnRefreshListener {
                cookieManager.flush()
                webView.reload()
            }

            webFrame.addView(webView)
            swipeRefresh.addView(webFrame)

            swipeRefresh
        }
    )
}

private fun keyClientPermissions(): Array<String> {
    val permissions = mutableListOf<String>()

    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.CINNAMON_BUN) {
        permissions.add(Manifest.permission.ACCESS_LOCAL_NETWORK)
    }

    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
        permissions.add(Manifest.permission.POST_NOTIFICATIONS)
    }

    permissions.add(Manifest.permission.RECORD_AUDIO)

    return permissions.distinct().toTypedArray()
}

private fun hasAllPermissions(context: Context, permissions: Array<String>): Boolean {
    return permissions.all {
        ContextCompat.checkSelfPermission(context, it) == PackageManager.PERMISSION_GRANTED
    }
}

@SuppressLint("BatteryLife")
private fun requestBatteryOptimizationBypass(context: Context) {
    val powerManager = context.getSystemService(Context.POWER_SERVICE) as? PowerManager ?: return

    if (powerManager.isIgnoringBatteryOptimizations(context.packageName)) return

    val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)
    if (prefs.getBoolean("batteryOptimizationBypassRequested", false)) return

    prefs.edit {
        putBoolean("batteryOptimizationBypassRequested", true)
    }

    runCatching {
        context.startActivity(
            Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS).apply {
                data = "package:${context.packageName}".toUri()
                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            }
        )
    }
}
