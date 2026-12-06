package app.auren.phone.ui

import android.Manifest
import android.content.pm.PackageManager
import android.graphics.SurfaceTexture
import android.view.Surface
import android.view.TextureView
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.gestures.detectTransformGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxScope
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.systemBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.KeyboardArrowDown
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.TransformOrigin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.onClick
import androidx.compose.ui.semantics.role
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.IntSize
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.content.ContextCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import app.auren.phone.LinkKind
import app.auren.phone.Remote
import app.auren.phone.ScreenStream
import app.auren.phone.ScreenViewport
import app.auren.phone.Talk
import kotlin.math.roundToInt

/** The live screens' own matte palette: no glow, no outlines, just tone. */
/** The live screens' own matte palette: aliased directly to Au so there is zero color drift. */
internal object Live {
    val Bg = Au.Night
    val Surface = Au.Glass
    val Raised = Au.Raised
    val Press = Au.Interactive
    val Text = Au.Text
    val Muted = Au.Muted
    val Faint = Au.Faint
    val Accent = Au.Accent
    val Red = Au.Red
}

/**
 * The PC's screen, live, with Auren still at hand: hold the orb to talk, or turn hands-free on, and its words
 * show in the caption bar under the stream. The stream runs while this screen is visible: it stops when the
 * app goes to the background or the screen closes, so the PC never records for nobody.
 */
@Composable
fun ScreenViewerScreen(
    onClose: () -> Unit,
    onOpenLive: () -> Unit,
    askMic: (() -> Unit) -> Unit,
    monitor: String? = null,
) {
    val status by ScreenStream.status.collectAsStateWithLifecycle()
    WatchScreen(active = true, monitor = monitor)
    val link by Remote.link.collectAsStateWithLifecycle()
    val st by Remote.state.collectAsStateWithLifecycle()
    val talk by Remote.talk.collectAsStateWithLifecycle()
    val level by Remote.level.collectAsStateWithLifecycle()
    val speaking by Remote.speaker.speaking.collectAsStateWithLifecycle()
    val conversation by Remote.conversation.collectAsStateWithLifecycle()
    val connected = link.kind == LinkKind.CONNECTED
    val caption = rememberCaption()
    val miniMood = moodOf(st.state, st.awaiting, connected).let { m ->
        when {
            m == Mood.OFF || m == Mood.AWAITING || m == Mood.ERROR -> m
            speaking -> Mood.SPEAKING
            talk != null && m == Mood.IDLE -> Mood.LISTENING
            else -> m
        }
    }

    Column(Modifier.fillMaxSize().background(Live.Bg).systemBarsPadding()) {
        Row(
            Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 8.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            RoundButton("Back", onClose) { Icon(Icons.AutoMirrored.Filled.ArrowBack, null, tint = Live.Text) }
            MonitorPill(status, Modifier.weight(1f))
            Pill("Live", onOpenLive, contentLabel = "Open Live mode")
        }
        ScreenVideo(status, Modifier.weight(1f).fillMaxWidth())
        Row(
            Modifier.fillMaxWidth().padding(start = 16.dp, end = 16.dp, top = 12.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            MiniVisor(miniMood, level, Modifier.size(44.dp), blindfold = st.blindfold)
            Spacer(Modifier.width(12.dp))
            CaptionLine(caption, st.ask, Modifier.weight(1f))
        }
        Row(
            Modifier.fillMaxWidth().padding(horizontal = 24.dp, vertical = 16.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            HandsFreeButton(conversation, connected, askMic)
            MicOrb(connected, talk, level, askMic, size = 68.dp)
            Spacer(Modifier.size(52.dp))
        }
    }
}

/**
 * Keeps the PC's screen streaming while [active] and the app is in the foreground. ON_STOP (the app goes to
 * the background, the phone locks) and leaving the composition both close /v1/screen.
 */
@Composable
internal fun WatchScreen(active: Boolean, monitor: String? = null) {
    val owner = LocalLifecycleOwner.current
    val wanted by rememberUpdatedState(monitor)
    val token = remember { Any() }
    LaunchedEffect(active, monitor) {
        if (active && !monitor.isNullOrBlank()) ScreenStream.switchMonitor(monitor)
    }
    DisposableEffect(owner, active) {
        if (!active) return@DisposableEffect onDispose { }
        val observer = LifecycleEventObserver { _, event ->
            when (event) {
                Lifecycle.Event.ON_START ->
                    ScreenStream.acquire(token, wanted?.ifEmpty { null } ?: ScreenStream.status.value.monitor.ifEmpty { null })
                Lifecycle.Event.ON_STOP -> ScreenStream.release(token)
                else -> Unit
            }
        }
        owner.lifecycle.addObserver(observer)       // a started owner sends ON_START right away
        onDispose {
            owner.lifecycle.removeObserver(observer)
            ScreenStream.release(token)
        }
    }
}

/**
 * The stream itself: the video fits the space with its own shape, pinch zooms, one finger pans the zoomed
 * picture, and a double tap zooms in or back out. A wait, an error or a stop shows over it.
 */
@Composable
internal fun ScreenVideo(status: ScreenStream.Status, modifier: Modifier = Modifier, onExpand: (() -> Unit)? = null) {
    val density = LocalDensity.current
    var box by remember { mutableStateOf(IntSize.Zero) }
    val vw = status.width.takeIf { it > 0 } ?: 16
    val vh = status.height.takeIf { it > 0 } ?: 9
    var vp by remember { mutableStateOf(ScreenViewport(1f, 1f, vw, vh)) }
    vp = vp.resized(box.width.toFloat().coerceAtLeast(1f), box.height.toFloat().coerceAtLeast(1f), vw, vh)
    val vpNow by rememberUpdatedState(vp)

    Box(
        modifier.clipToBounds().background(Color.Black).onSizeChanged { box = it }
            .pointerInput(Unit) {
                detectTransformGestures { centroid, pan, zoom, _ ->
                    vp = vpNow.zoom(zoom, centroid.x, centroid.y, pan.x, pan.y)
                }
            }
            .pointerInput(Unit) { detectTapGestures(onDoubleTap = { vp = vpNow.toggle(it.x, it.y) }) }
            .semantics { contentDescription = "The PC's screen, live. Pinch to zoom." },
    ) {
        Box(
            Modifier.fillMaxSize().graphicsLayer {
                transformOrigin = TransformOrigin(0f, 0f)
                scaleX = vp.scale
                scaleY = vp.scale
                translationX = vp.offsetX
                translationY = vp.offsetY
            },
        ) {
            AndroidView(
                factory = { ctx -> TextureView(ctx).apply { surfaceTextureListener = SurfaceLink() } },
                modifier = Modifier.offset { IntOffset(vp.fitLeft.roundToInt(), vp.fitTop.roundToInt()) }
                    .size(with(density) { vp.fitWidth.toDp() }, with(density) { vp.fitHeight.toDp() }),
            )
        }
        StreamState(status)
        if (onExpand != null && status.showing) {
            Box(Modifier.align(Alignment.TopEnd).padding(10.dp)) {
                RoundButton("Full screen", onExpand, size = 36.dp, fill = Color.Black.copy(alpha = 0.55f)) {
                    ExpandGlyph(Live.Text)
                }
            }
        }
    }
}

/** A wait, an error or a stop, over the video. */
@Composable
private fun BoxScope.StreamState(status: ScreenStream.Status) {
    val waiting = status.phase == ScreenStream.Phase.Connecting ||
        (status.phase == ScreenStream.Phase.Live && !status.showing)
    val over = status.phase == ScreenStream.Phase.Error || status.phase == ScreenStream.Phase.Idle
    AnimatedVisibility(waiting || over, Modifier.matchParentSize(), enter = fadeIn(), exit = fadeOut()) {
        Column(
            Modifier.fillMaxSize().background(if (over) Live.Bg else Color.Transparent).padding(24.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(14.dp, Alignment.CenterVertically),
        ) {
            if (waiting) {
                CircularProgressIndicator(Modifier.size(26.dp), color = Live.Muted, strokeWidth = 2.dp)
                Text(status.message.ifEmpty { "Waiting for the first frame…" }, color = Live.Muted, fontSize = 14.sp)
            } else {
                ScreenGlyph(Live.Faint, Modifier.size(40.dp))
                Text(
                    if (status.phase == ScreenStream.Phase.Error) "The screen isn't showing" else "The stream stopped",
                    color = Live.Text, fontSize = 16.sp, fontWeight = FontWeight.Medium,
                )
                if (status.message.isNotEmpty()) {
                    Text(status.message.replaceFirstChar { it.uppercase() }, color = Live.Muted, fontSize = 14.sp)
                }
                Pill("Watch again", { ScreenStream.restart(status.monitor.ifEmpty { null }) }, icon = Icons.Filled.Refresh)
            }
        }
    }
}

/** Hands the TextureView's surface to the stream; the decoder lets go of it before it is released. */
private class SurfaceLink : TextureView.SurfaceTextureListener {
    private var surface: Surface? = null

    override fun onSurfaceTextureAvailable(texture: SurfaceTexture, width: Int, height: Int) {
        surface = Surface(texture).also { ScreenStream.attach(it) }
    }

    override fun onSurfaceTextureSizeChanged(texture: SurfaceTexture, width: Int, height: Int) = Unit

    override fun onSurfaceTextureDestroyed(texture: SurfaceTexture): Boolean {
        surface?.let {
            ScreenStream.detach(it)
            it.release()
        }
        surface = null
        return true
    }

    override fun onSurfaceTextureUpdated(texture: SurfaceTexture) = Unit
}

/** The monitor being shown; a tap picks another when the PC has more than one. */
@Composable
private fun MonitorPill(status: ScreenStream.Status, modifier: Modifier = Modifier) {
    var open by remember { mutableStateOf(false) }
    val many = status.monitors.size > 1
    val name = status.monitor.ifEmpty { "PC screen" }
    Box(modifier, contentAlignment = Alignment.Center) {
        Row(
            Modifier.clip(CircleShape).background(Live.Surface)
                .then(if (many) Modifier.clickable(onClickLabel = "Choose a monitor") { open = true } else Modifier)
                .padding(horizontal = 14.dp, vertical = 9.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            LiveDot(status.phase == ScreenStream.Phase.Live && status.showing)
            Spacer(Modifier.width(8.dp))
            Text(name, color = Live.Text, fontSize = 14.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
            if (many) Icon(Icons.Filled.KeyboardArrowDown, null, tint = Live.Muted, modifier = Modifier.size(18.dp))
        }
        DropdownMenu(open, { open = false }) {
            status.monitors.forEach { m ->
                DropdownMenuItem(
                    text = { Text("${m.name}  ·  ${m.width}×${m.height}") },
                    onClick = {
                        open = false
                        if (m.name != status.monitor) ScreenStream.switchMonitor(m.name)
                    },
                )
            }
        }
    }
}

@Composable
private fun LiveDot(on: Boolean) {
    val c = if (on) Live.Red else Live.Faint
    Canvas(Modifier.size(8.dp)) { drawCircle(c) }
}

/** One line of what Auren is doing or saying, next to the small mascot. */
@Composable
private fun CaptionLine(caption: Caption?, ask: String, modifier: Modifier = Modifier) {
    Column(modifier) {
        when {
            caption == null -> Text("Hold to talk, or go hands-free", color = Live.Faint, fontSize = 14.sp)
            caption.kind == CaptionKind.AWAITING -> {
                Text(caption.text, color = Live.Text, fontSize = 15.sp, maxLines = 2, overflow = TextOverflow.Ellipsis)
                Row(Modifier.padding(top = 6.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Pill("Yes", { Remote.answer(true, ask) }, fill = Live.Accent, small = true)
                    Pill("No", { Remote.answer(false, ask) }, small = true)
                }
            }
            else -> {
                if (caption.heard.isNotBlank()) {
                    Text(caption.heard, color = Live.Muted, fontSize = 13.sp, maxLines = 1, overflow = TextOverflow.Ellipsis,
                        fontStyle = androidx.compose.ui.text.font.FontStyle.Italic)
                }
                Text(caption.text, color = if (caption.kind == CaptionKind.ERROR) Live.Red else Live.Text,
                    fontSize = 15.sp, maxLines = 2, overflow = TextOverflow.Ellipsis)
            }
        }
    }
}

// --- controls shared with Live mode -------------------------------------------------------------------------

@Composable
internal fun RoundButton(
    label: String,
    onClick: () -> Unit,
    size: Dp = 44.dp,
    fill: Color = Live.Surface,
    enabled: Boolean = true,
    content: @Composable () -> Unit,
) {
    Box(
        Modifier.size(size).clip(CircleShape).background(fill)
            .clickable(enabled = enabled, role = Role.Button, onClickLabel = label, onClick = onClick)
            .semantics { contentDescription = label },
        contentAlignment = Alignment.Center,
    ) { content() }
}

@Composable
internal fun Pill(
    text: String,
    onClick: () -> Unit,
    fill: Color = Live.Surface,
    icon: ImageVector? = null,
    small: Boolean = false,
    contentLabel: String = text,
) {
    Row(
        Modifier.clip(CircleShape).background(fill)
            .clickable(role = Role.Button, onClickLabel = contentLabel, onClick = onClick)
            .padding(horizontal = if (small) 14.dp else 16.dp, vertical = if (small) 6.dp else 9.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        if (icon != null) {
            Icon(icon, null, tint = Live.Text, modifier = Modifier.size(16.dp))
            Spacer(Modifier.width(6.dp))
        }
        Text(text, color = Live.Text, fontSize = if (small) 13.sp else 14.sp, fontWeight = FontWeight.Medium)
    }
}

/**
 * Hold to talk: it listens while held and sends on release; a cancelled gesture drops the recording. A tap
 * while it listens (hands-free too) sends what it heard. Without the microphone permission it asks first.
 */
@Composable
internal fun MicOrb(enabled: Boolean, talk: Talk?, level: Float, askMic: (() -> Unit) -> Unit, size: Dp = 64.dp) {
    val on = talk != null
    val enabledNow by rememberUpdatedState(enabled)
    val talkNow by rememberUpdatedState(talk)
    val haptics = LocalHapticFeedback.current
    val ctx = LocalContext.current
    val lv by animateFloatAsState(if (on) level else 0f, tween(90), label = "lv")
    val onness by animateFloatAsState(if (on) 1f else 0f, tween(200), label = "on")
    Box(
        contentAlignment = Alignment.Center,
        modifier = Modifier.size(size + 20.dp)
            .semantics {
                role = Role.Button
                contentDescription = if (on) "Send voice message" else "Hold to talk"
                stateDescription = if (on) "Listening" else "Idle"
                onClick(label = if (on) "Send" else "Talk") {
                    if (talkNow != null) {
                        Remote.talkStop()
                        true
                    } else if (enabledNow) {
                        askMic { Remote.talkStart(handsFree = false) }
                        true
                    } else false
                }
            }
            .pointerInput(Unit) {
                awaitEachGesture {
                    val down = awaitFirstDown(requireUnconsumed = false)
                    if (talkNow != null) {
                        haptics.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                        Remote.talkStop()
                        return@awaitEachGesture
                    }
                    if (!enabledNow) return@awaitEachGesture
                    if (ContextCompat.checkSelfPermission(ctx, Manifest.permission.RECORD_AUDIO) !=
                        PackageManager.PERMISSION_GRANTED
                    ) {
                        askMic {}                   // no recording starts after the dialog: the finger has lifted
                        return@awaitEachGesture
                    }
                    haptics.performHapticFeedback(HapticFeedbackType.LongPress)
                    val mine = if (Remote.talkStart(handsFree = false)) Remote.talk.value?.id else null
                    var released = false
                    try {
                        while (true) {
                            val event = awaitPointerEvent()
                            val change = event.changes.firstOrNull { it.id == down.id } ?: event.changes.firstOrNull()
                            if (change == null || !change.pressed) {
                                released = change != null
                                break
                            }
                        }
                    } finally {
                        if (mine != null && Remote.talk.value?.id == mine) {
                            if (released) Remote.talkStop() else Remote.cancel()
                        }
                    }
                }
            },
    ) {
        Canvas(Modifier.fillMaxSize()) {
            val r = (this.size.minDimension / 2) * (size.toPx() / (size + 20.dp).toPx())
            if (on) drawCircle(Live.Accent.copy(alpha = 0.16f + 0.2f * lv), r * (1.08f + 0.22f * lv))
            drawCircle(
                when {
                    !enabled && !on -> Live.Raised
                    on -> Live.Accent.copy(alpha = 0.9f + 0.1f * onness)
                    else -> Live.Accent
                },
                r,
            )
        }
        MicGlyph(if (enabled || on) Color.White else Live.Faint, Modifier.size(size * 0.36f))
    }
}

/** Hands-free on or off: a live conversation that listens again after each reply. */
@Composable
internal fun HandsFreeButton(conversation: Boolean, enabled: Boolean, askMic: (() -> Unit) -> Unit, size: Dp = 52.dp) {
    RoundButton(
        if (conversation) "Turn hands-free off" else "Go hands-free",
        { if (conversation) Remote.stopConversation() else askMic { Remote.startConversation() } },
        size = size,
        fill = if (conversation) Live.Accent else Live.Surface,
        enabled = enabled || conversation,
    ) {
        WaveGlyph(if (enabled || conversation) Color.White else Live.Faint, Modifier.size(size * 0.42f))
    }
}

// --- glyphs (material-icons-core has no microphone, pause or captions) -------------------------------------

@Composable
internal fun MicGlyph(color: Color, modifier: Modifier = Modifier.size(22.dp)) {
    Canvas(modifier) {
        val w = size.width
        val s = Stroke(w * 0.09f, cap = StrokeCap.Round)
        drawRoundRect(color, Offset(w * 0.36f, w * 0.06f), Size(w * 0.28f, w * 0.5f), CornerRadius(w * 0.14f))
        drawArc(color, 0f, 180f, false, Offset(w * 0.22f, w * 0.26f), Size(w * 0.56f, w * 0.48f), style = s)
        drawLine(color, Offset(w * 0.5f, w * 0.74f), Offset(w * 0.5f, w * 0.92f), w * 0.09f)
    }
}

@Composable
internal fun WaveGlyph(color: Color, modifier: Modifier = Modifier.size(22.dp)) {
    Canvas(modifier) {
        val w = size.width
        val h = size.height
        listOf(0.35f, 0.7f, 1f, 0.6f, 0.3f).forEachIndexed { i, k ->
            val x = w * (0.1f + i * 0.2f)
            drawLine(color, Offset(x, h / 2 - h * 0.42f * k), Offset(x, h / 2 + h * 0.42f * k), w * 0.1f, StrokeCap.Round)
        }
    }
}

@Composable
internal fun PauseGlyph(color: Color, modifier: Modifier = Modifier.size(22.dp)) {
    Canvas(modifier) {
        val w = size.width
        val bar = Size(w * 0.22f, w * 0.7f)
        drawRoundRect(color, Offset(w * 0.2f, w * 0.15f), bar, CornerRadius(w * 0.06f))
        drawRoundRect(color, Offset(w * 0.58f, w * 0.15f), bar, CornerRadius(w * 0.06f))
    }
}

@Composable
internal fun CaptionsGlyph(color: Color, modifier: Modifier = Modifier.size(22.dp)) {
    Canvas(modifier) {
        val w = size.width
        val s = Stroke(w * 0.08f, cap = StrokeCap.Round)
        drawRoundRect(color, Offset(w * 0.06f, w * 0.18f), Size(w * 0.88f, w * 0.64f), CornerRadius(w * 0.12f), style = s)
        drawLine(color, Offset(w * 0.24f, w * 0.44f), Offset(w * 0.5f, w * 0.44f), w * 0.08f, StrokeCap.Round)
        drawLine(color, Offset(w * 0.58f, w * 0.44f), Offset(w * 0.76f, w * 0.44f), w * 0.08f, StrokeCap.Round)
        drawLine(color, Offset(w * 0.24f, w * 0.6f), Offset(w * 0.4f, w * 0.6f), w * 0.08f, StrokeCap.Round)
        drawLine(color, Offset(w * 0.48f, w * 0.6f), Offset(w * 0.76f, w * 0.6f), w * 0.08f, StrokeCap.Round)
    }
}

@Composable
internal fun ScreenGlyph(color: Color, modifier: Modifier = Modifier.size(22.dp)) {
    Canvas(modifier) {
        val w = size.width
        val s = Stroke(w * 0.08f, cap = StrokeCap.Round)
        drawRoundRect(color, Offset(w * 0.08f, w * 0.14f), Size(w * 0.84f, w * 0.56f), CornerRadius(w * 0.08f), style = s)
        drawLine(color, Offset(w * 0.5f, w * 0.7f), Offset(w * 0.5f, w * 0.84f), w * 0.08f)
        drawLine(color, Offset(w * 0.3f, w * 0.86f), Offset(w * 0.7f, w * 0.86f), w * 0.08f, StrokeCap.Round)
    }
}

@Composable
private fun ExpandGlyph(color: Color, modifier: Modifier = Modifier.size(16.dp)) {
    Canvas(modifier) {
        val w = size.width
        val t = w * 0.12f
        fun corner(x: Float, y: Float, dx: Float, dy: Float) {
            drawLine(color, Offset(x, y), Offset(x + dx * w * 0.32f, y), t, StrokeCap.Round)
            drawLine(color, Offset(x, y), Offset(x, y + dy * w * 0.32f), t, StrokeCap.Round)
        }
        corner(w * 0.08f, w * 0.08f, 1f, 1f)
        corner(w * 0.92f, w * 0.08f, -1f, 1f)
        corner(w * 0.08f, w * 0.92f, 1f, -1f)
        corner(w * 0.92f, w * 0.92f, -1f, -1f)
    }
}

/** What the captions show: the state's words, the last thing said held for a moment after it ends. */
@Composable
internal fun rememberCaption(): Caption? {
    val st by Remote.state.collectAsStateWithLifecycle()
    val steps by Remote.liveSteps.collectAsStateWithLifecycle()
    var held by remember { mutableStateOf("") }
    LaunchedEffect(st.state, st.detail) {
        when (st.state) {
            "speaking" -> if (st.detail.isNotBlank()) held = st.detail
            "listening", "thinking", "working", "error" -> held = ""
            else -> if (held.isNotEmpty()) {
                kotlinx.coroutines.delay(HOLD_MS)
                held = ""
            }
        }
    }
    return captionOf(st, steps.lastOrNull()?.label, held)
}

private const val HOLD_MS = 2_500L
