package app.auren.phone

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.consumeWindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Snackbar
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import app.auren.phone.ui.Au
import app.auren.phone.ui.AuBackground
import app.auren.phone.ui.AuMotion
import app.auren.phone.ui.moodOf
import app.auren.phone.ui.AurenTheme
import app.auren.phone.ui.DeskScreen
import app.auren.phone.ui.HomeScreen
import app.auren.phone.ui.InboxScreen
import app.auren.phone.ui.PairScreen
import app.auren.phone.ui.SettingsScreen

enum class Screen { HOME, DESK, PAIR, INBOX, SETTINGS }

class MainActivity : ComponentActivity() {
    /** A pairing link that opened the app (auren://pair?...): it fills the pair screen, never pairs by itself. */
    private val pairLink = mutableStateOf<String?>(null)

    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge(
            statusBarStyle = SystemBarStyle.dark(android.graphics.Color.TRANSPARENT),
            navigationBarStyle = SystemBarStyle.dark(android.graphics.Color.TRANSPARENT),
        )
        super.onCreate(savedInstanceState)
        take(intent)
        setContent { AurenTheme { App(pairLink.value) { pairLink.value = null } } }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        take(intent)
    }

    override fun onStart() {
        super.onStart()
        Remote.start()
        Updates.checkIfDue()
    }

    override fun onStop() {
        super.onStop()
        Remote.stop()
    }

    private fun take(i: Intent?) {
        when (i?.action) {
            Intent.ACTION_VIEW -> i.dataString?.takeIf { it.startsWith("auren://pair") }?.let { pairLink.value = it }
        }
    }
}

@Composable
private fun App(pairLink: String?, pairLinkUsed: () -> Unit) {
    val link by Remote.link.collectAsStateWithLifecycle()
    var screen by rememberSaveable { mutableStateOf(if (Remote.store.pc == null) Screen.PAIR else Screen.HOME) }
    if (pairLink != null && screen != Screen.PAIR) screen = Screen.PAIR
    if (link.kind == LinkKind.UNPAIRED && screen != Screen.PAIR) screen = Screen.PAIR
    val snack = remember { SnackbarHostState() }
    LaunchedEffect(Unit) { Remote.notices.collect { snack.showSnackbar(it) } }

    val ctx = androidx.compose.ui.platform.LocalContext.current
    var pendingMicAction by remember { mutableStateOf<(() -> Unit)?>(null) }
    val askMicPermission = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { ok ->
        val action = pendingMicAction
        pendingMicAction = null
        if (ok) action?.invoke()
        else Remote.say("Auren needs the microphone to hear you")
    }
    val askMic: (() -> Unit) -> Unit = { action ->
        if (ContextCompat.checkSelfPermission(ctx, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) {
            action()
        } else {
            pendingMicAction = action
            askMicPermission.launch(Manifest.permission.RECORD_AUDIO)
        }
    }

    val askNotifications = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { }
    val conversation by Remote.conversation.collectAsStateWithLifecycle()
    LaunchedEffect(conversation) {
        if (conversation && Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU &&
            ContextCompat.checkSelfPermission(ctx, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
        ) {
            askNotifications.launch(Manifest.permission.POST_NOTIFICATIONS)
        }
    }

    val confirmUpdate by Updates.confirm.collectAsStateWithLifecycle(minActiveState = Lifecycle.State.RESUMED)
    LaunchedEffect(confirmUpdate) {
        confirmUpdate?.let { Updates.confirmOpened(runCatching { ctx.startActivity(it) }.isSuccess) }
    }

    BackHandler(screen == Screen.DESK || screen == Screen.INBOX || screen == Screen.SETTINGS || (screen == Screen.PAIR && Remote.store.pc != null)) {
        screen = Screen.HOME
    }

    // The sky behind every screen, lit by what Auren is doing.
    val st by Remote.state.collectAsStateWithLifecycle()
    AuBackground(moodOf(st.state, st.awaiting, link.kind == LinkKind.CONNECTED))

    Scaffold(
        containerColor = androidx.compose.ui.graphics.Color.Transparent,
        snackbarHost = {
            SnackbarHost(
                snack,
                modifier = Modifier.padding(bottom = if (screen == Screen.HOME) 76.dp else 12.dp),
            ) {
                Snackbar(
                    containerColor = Au.Overlay,
                    contentColor = Au.Text,
                    shape = RoundedCornerShape(18.dp),
                ) {
                    Text(it.visuals.message)
                }
            }
        },
    ) { pad ->
        Box(
            Modifier
                .fillMaxSize()
                .padding(pad)
                .consumeWindowInsets(pad)
                .imePadding(),
        ) {
            AnimatedContent(
                targetState = screen,
                transitionSpec = {
                    fadeIn(tween(AuMotion.MEDIUM, easing = AuMotion.Ease)) togetherWith
                        fadeOut(tween(AuMotion.FAST, easing = AuMotion.Ease))
                },
                label = "screen",
            ) { cur ->
                when (cur) {
                    Screen.PAIR -> PairScreen(
                        prefill = pairLink,
                        onPaired = { pairLinkUsed(); screen = Screen.HOME },
                        onBack = if (Remote.store.pc != null) ({ pairLinkUsed(); screen = Screen.HOME }) else null,
                    )
                    Screen.HOME -> HomeScreen(
                        onDesk = { screen = Screen.DESK },
                        onInbox = { screen = Screen.INBOX },
                        onSettings = { screen = Screen.SETTINGS },
                        onPairAgain = { Remote.unpair(); screen = Screen.PAIR },
                        askMic = askMic,
                    )
                    Screen.DESK -> DeskScreen(
                        onBack = { screen = Screen.HOME },
                        onAskInChat = { prompt ->
                            Remote.ask(prompt)
                            screen = Screen.HOME
                        },
                        onRunRoutine = { routine ->
                            Remote.runRoutine(routine.id, routine.title)
                            screen = Screen.HOME
                        },
                    )
                    Screen.INBOX -> InboxScreen(
                        onBack = { screen = Screen.HOME },
                        onAskAbout = { prompt ->
                            Remote.ask(prompt)
                            screen = Screen.HOME
                        },
                    )
                    Screen.SETTINGS -> SettingsScreen(
                        onBack = { screen = Screen.HOME },
                        onUnpaired = { screen = Screen.PAIR },
                    )
                }
            }
        }
    }
}
