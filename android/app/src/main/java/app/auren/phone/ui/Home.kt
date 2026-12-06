package app.auren.phone.ui

import android.Manifest
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.text.format.DateFormat
import androidx.core.content.ContextCompat
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateDpAsState
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.animation.expandVertically
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.shrinkVertically
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.defaultMinSize
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material.icons.automirrored.filled.Send
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Email
import androidx.compose.material.icons.filled.KeyboardArrowDown
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.Share
import androidx.compose.material3.AssistChip
import androidx.compose.material3.AssistChipDefaults
import androidx.compose.material3.Badge
import androidx.compose.material3.BadgedBox
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.IconButton
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshotFlow
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.input.key.Key
import androidx.compose.ui.input.key.KeyEventType
import androidx.compose.ui.input.key.isShiftPressed
import androidx.compose.ui.input.key.key
import androidx.compose.ui.input.key.onPreviewKeyEvent
import androidx.compose.ui.input.key.type
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.platform.LocalSoftwareKeyboardController
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.ui.semantics.CustomAccessibilityAction
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.customActions
import androidx.compose.ui.semantics.onClick
import androidx.compose.ui.semantics.role
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import app.auren.phone.ActivityStep
import app.auren.phone.AurenState
import app.auren.phone.Delivery
import app.auren.phone.InboxItem
import app.auren.phone.Line
import app.auren.phone.Link
import app.auren.phone.LinkKind
import app.auren.phone.Remote
import app.auren.phone.Talk
import app.auren.phone.UpdateStatus
import app.auren.phone.Updates
import app.auren.phone.Who
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import java.util.Calendar
import java.util.Date
import kotlin.math.abs
import kotlin.math.sin

@Composable
fun HomeScreen(
    onDesk: () -> Unit,
    onInbox: () -> Unit,
    onSettings: () -> Unit,
    onPairAgain: () -> Unit,
    askMic: (() -> Unit) -> Unit,
) {
    val link by Remote.link.collectAsStateWithLifecycle()
    val st by Remote.state.collectAsStateWithLifecycle()
    val pc by Remote.pcFlow.collectAsStateWithLifecycle()
    val lines by Remote.lines.collectAsStateWithLifecycle()
    val talk by Remote.talk.collectAsStateWithLifecycle()
    val level by Remote.level.collectAsStateWithLifecycle()
    val unread by Remote.unread.collectAsStateWithLifecycle()
    val draft by Remote.draft.collectAsStateWithLifecycle()
    val recentAsks by Remote.recentAsks.collectAsStateWithLifecycle()
    val desk by Remote.desk.collectAsStateWithLifecycle()
    val liveSteps by Remote.liveSteps.collectAsStateWithLifecycle()
    val readAloud by Remote.readAloud.collectAsStateWithLifecycle()
    val inbox by Remote.inbox.collectAsStateWithLifecycle()
    val update by Updates.status.collectAsStateWithLifecycle()

    val speaking by Remote.speaker.speaking.collectAsStateWithLifecycle()
    val connected = link.kind == LinkKind.CONNECTED
    // What the mascot shows: the PC's state, plus what this phone is doing (holding the mic, reading a reply aloud).
    val mood = moodOf(st.state, st.awaiting, connected).let { m ->
        when {
            m == Mood.OFF || m == Mood.AWAITING || m == Mood.ERROR -> m
            talk != null && m == Mood.IDLE -> Mood.LISTENING
            speaking && m == Mood.IDLE -> Mood.SPEAKING
            else -> m
        }
    }
    var showControls by remember { mutableStateOf(false) }
    var lastInboxId by remember { mutableLongStateOf(inbox.firstOrNull()?.id ?: 0L) }
    var freshInboxItem by remember { mutableStateOf<InboxItem?>(null) }

    LaunchedEffect(inbox) {
        val newest = inbox.firstOrNull() ?: return@LaunchedEffect
        if (newest.id > lastInboxId) {
            lastInboxId = newest.id
            freshInboxItem = newest
        }
    }
    LaunchedEffect(freshInboxItem?.id, unread) {
        if (unread == 0 && freshInboxItem != null) freshInboxItem = null
        if (freshInboxItem != null) {
            delay(15_000L)
            freshInboxItem = null
        }
    }

    val haptics = LocalHapticFeedback.current
    LaunchedEffect(st.awaiting) {
        if (st.awaiting && connected) haptics.performHapticFeedback(HapticFeedbackType.LongPress)
    }

    Column(Modifier.fillMaxSize().padding(horizontal = 16.dp)) {
        // 1. Compact Top Bar (with live mini-visor when chat has messages)
        TopBar(
            pcName = pc?.name ?: "PC",
            link = link,
            st = st,
            mood = mood,
            level = level,
            showMiniVisor = lines.isNotEmpty(),
            blindfold = st.blindfold,
            readAloud = readAloud,
            unread = unread,
            updateAvailable = update is UpdateStatus.Available,
            onDesk = onDesk,
            onControls = { showControls = true },
            onInbox = onInbox,
            onSettings = onSettings,
        )

        // 2. Disconnected / Revoked banner
        AnimatedVisibility(
            visible = !connected && link.kind != LinkKind.CONNECTING,
            enter = expandVertically() + fadeIn(),
            exit = shrinkVertically() + fadeOut(),
        ) {
            LinkCard(pc?.name ?: "your PC", link, onPairAgain)
        }

        // 2b. Live Inbox arrival chip (closes "Get PC screenshot" & send_to_phone loop when in chat)
        AnimatedVisibility(
            visible = lines.isNotEmpty() && freshInboxItem != null,
            enter = expandVertically() + fadeIn(),
            exit = shrinkVertically() + fadeOut(),
        ) {
            val arrived = freshInboxItem
            if (arrived != null) {
                Surface(
                    onClick = { freshInboxItem = null; onInbox() },
                    shape = RoundedCornerShape(18.dp),
                    color = Au.Raised.copy(alpha = 0.92f),
                    border = BorderStroke(1.dp, Au.Gold.copy(alpha = 0.45f)),
                    modifier = Modifier.fillMaxWidth().padding(bottom = 6.dp),
                ) {
                    Row(
                        Modifier.padding(horizontal = 12.dp, vertical = 8.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        IconWell(Icons.Filled.Email, Au.Gold, size = 28.dp)
                        Spacer(Modifier.width(10.dp))
                        Text(
                            (arrived.title.ifBlank { "New ${arrived.kind} from ${pc?.name ?: "PC"}" }) + " · Open Inbox",
                            color = Au.Text,
                            fontSize = 12.5.sp,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                            modifier = Modifier.weight(1f),
                        )
                        IconButton(onClick = { freshInboxItem = null }, modifier = Modifier.size(28.dp)) {
                            Icon(Icons.Filled.Close, "Dismiss", tint = Au.Muted, modifier = Modifier.size(15.dp))
                        }
                    }
                }
            }
        }

        // 3. Main Content: Hero empty state OR Persistent Chat Stream
        Box(Modifier.weight(1f).fillMaxWidth()) {
            if (lines.isEmpty()) {
                HeroEmptyState(
                    mood = mood,
                    blindfold = st.blindfold,
                    level = level,
                    st = st,
                    desk = desk,
                    connected = connected,
                    talkOpening = talk != null,
                    unread = unread,
                    recentAsks = recentAsks,
                    onAsk = { Remote.ask(it) },
                    onLoadDraft = { Remote.setDraft(it) },
                    onHandsFree = { askMic { Remote.startConversation() } },
                    onInbox = onInbox,
                    onDesk = onDesk,
                )
            } else {
                ConversationList(
                    lines = lines,
                    pcName = pc?.name ?: "PC",
                    connected = connected,
                    onAsk = { Remote.ask(it) },
                    onAskAgain = { Remote.askAgain(it) },
                    onLoadDraft = { Remote.setDraft(it) },
                    onSpeak = { Remote.speakLine(it) },
                )
            }
        }

        // 4. Pinned Approval Card (never scrolls away)
        AnimatedVisibility(
            visible = st.awaiting && connected,
            enter = expandVertically() + fadeIn(),
            exit = shrinkVertically() + fadeOut(),
        ) {
            ApprovalCard(st.question, st.ask, st.until)
        }

        // 5. Live Activity Strip (shown when active, hands-free, busy at desk, or error)
        LiveStrip(
            connected = connected,
            st = st,
            liveSteps = liveSteps,
            talk = talk,
            mood = mood,
            level = level,
            showCompanion = lines.isNotEmpty(),
        )

        // 6. Sleek One-Row Ergonomic Voice + Text Dock
        Dock(
            connected = connected,
            st = st,
            talk = talk,
            level = level,
            draft = draft,
            onDraftChange = { Remote.setDraft(it) },
            onSend = { Remote.ask(it) },
            askMic = askMic,
        )
    }

    if (showControls) {
        QuickControlsSheet(
            onDismiss = { showControls = false },
            onOpenDesk = onDesk,
            onOpenSettings = onSettings,
        )
    }
}

@Composable
private fun TopBar(
    pcName: String,
    link: Link,
    st: AurenState,
    mood: Mood,
    level: Float,
    showMiniVisor: Boolean,
    blindfold: Boolean,
    readAloud: Boolean,
    unread: Int,
    updateAvailable: Boolean,
    onDesk: () -> Unit,
    onControls: () -> Unit,
    onInbox: () -> Unit,
    onSettings: () -> Unit,
) {
    val (dot, label) = when (link.kind) {
        LinkKind.CONNECTED -> (if (st.blindfold) Au.Holo else Au.Green) to "$pcName · ${link.via.lowercase()}"
        LinkKind.CONNECTING -> Au.Holo to "connecting"
        LinkKind.UNREACHABLE -> Au.Red to "$pcName offline"
        LinkKind.SERVER_OFF -> Au.Red to "auren off"
        LinkKind.REVOKED -> Au.Red to "unpaired"
        LinkKind.UNPAIRED -> Au.Faint to "not paired"
    }

    // One frosted capsule: who and where on the left, brain / inbox / settings on the right.
    Row(
        Modifier
            .fillMaxWidth()
            .padding(top = 8.dp, bottom = 6.dp)
            .auSurface(RoundedCornerShape(50), Au.Glass.copy(alpha = 0.78f))
            .padding(start = 6.dp, end = 2.dp, top = 4.dp, bottom = 4.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Row(
            Modifier
                .weight(1f)
                .clip(RoundedCornerShape(50))
                .clickable(onClick = onDesk)
                .semantics { role = Role.Button; contentDescription = "Open Desk Hub, $label" }
                .padding(end = 6.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Box(
                Modifier
                    .size(38.dp)
                    .clip(CircleShape)
                    .background(Brush.radialGradient(listOf(mood.tint().copy(alpha = 0.22f), Au.Night.copy(alpha = 0.6f)))),
                contentAlignment = Alignment.Center,
            ) {
                if (showMiniVisor) {
                    MiniVisor(mood, level, Modifier.size(34.dp), blindfold = blindfold)
                } else {
                    Text("A", color = Au.Gold, fontFamily = Mono, fontWeight = FontWeight.Bold, fontSize = 16.sp)
                }
            }
            Spacer(Modifier.width(9.dp))
            Column(Modifier.weight(1f, fill = false)) {
                Caps("Auren", Au.Gold, size = 10)
                Row(verticalAlignment = Alignment.CenterVertically) {
                    GlowDot(dot, size = 10.dp)
                    Spacer(Modifier.width(4.dp))
                    Text(
                        label,
                        color = Au.Dim,
                        fontSize = 12.sp,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                }
            }
        }

        // Quick Brain & Voice controls pill
        Surface(
            onClick = onControls,
            shape = RoundedCornerShape(50),
            color = Au.Interactive.copy(alpha = 0.8f),
            modifier = Modifier.padding(end = 2.dp),
        ) {
            Row(
                Modifier.padding(horizontal = 10.dp, vertical = 6.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Icon(
                    if (readAloud) AuIcons.Speaker else AuIcons.Tune,
                    contentDescription = "Quick controls",
                    tint = if (readAloud) Au.Gold else Au.Dim,
                    modifier = Modifier.size(15.dp),
                )
                Spacer(Modifier.width(5.dp))
                Text(
                    brainBadgeLabel(st),
                    color = Au.Text,
                    fontSize = 11.5.sp,
                    fontWeight = FontWeight.Medium,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.widthIn(max = 96.dp),
                )
            }
        }

        if (showMiniVisor) {
            IconButton(
                onClick = { Remote.forget() },
                enabled = link.kind == LinkKind.CONNECTED,
                modifier = Modifier.size(38.dp),
            ) {
                Icon(
                    Icons.Filled.Refresh,
                    "Fresh conversation",
                    tint = if (link.kind == LinkKind.CONNECTED) Au.Dim else Au.Faint,
                    modifier = Modifier.size(19.dp),
                )
            }
        }

        IconButton(onClick = onInbox, modifier = Modifier.size(38.dp)) {
            BadgedBox(
                badge = {
                    if (unread > 0) Badge(containerColor = Au.Gold, contentColor = Au.Ink) {
                        Text(if (unread > 99) "99+" else "$unread", fontWeight = FontWeight.Bold)
                    }
                },
            ) {
                Icon(Icons.Filled.Email, "Inbox", tint = if (unread > 0) Au.Text else Au.Dim, modifier = Modifier.size(20.dp))
            }
        }

        IconButton(onClick = onSettings, modifier = Modifier.size(38.dp)) {
            BadgedBox(
                badge = {
                    if (updateAvailable) Badge(Modifier.size(8.dp), containerColor = Au.Gold)
                },
            ) {
                Icon(
                    Icons.Filled.Settings,
                    if (updateAvailable) "Settings, update ready" else "Settings",
                    tint = Au.Dim,
                    modifier = Modifier.size(20.dp),
                )
            }
        }
    }
}

@Composable
private fun LinkCard(pcName: String, link: Link, onPairAgain: () -> Unit) {
    val ctx = LocalContext.current
    val (title, body) = when (link.kind) {
        LinkKind.UNREACHABLE -> "Can't reach $pcName" to
            "Check that your PC is awake on Wi-Fi or Tailscale is active on both devices."
        LinkKind.SERVER_OFF -> "$pcName is reachable, Auren isn't running" to
            "Start Auren on your PC, or run `auren doctor` to inspect the phone server."
        LinkKind.REVOKED -> "This phone was unpaired" to
            "Its key was revoked on $pcName. Pair again to reconnect."
        else -> "" to ""
    }
    GlassCard(
        modifier = Modifier.padding(top = 6.dp, bottom = 4.dp),
        background = Au.Glass,
        borderTop = Au.Red.copy(alpha = 0.65f),
        borderBottom = Au.Red.copy(alpha = 0.25f),
    ) {
        Text(title, color = Au.Text, fontSize = 15.sp, fontWeight = FontWeight.Medium)
        Text(body, color = Au.Dim, fontSize = 13.sp, lineHeight = 18.sp, modifier = Modifier.padding(top = 3.dp))
        Row(Modifier.padding(top = 10.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            when (link.kind) {
                LinkKind.UNREACHABLE -> GoldButton("Open Tailscale", minHeight = 38.dp) {
                    val i = ctx.packageManager.getLaunchIntentForPackage("com.tailscale.ipn")
                        ?: Intent(Intent.ACTION_VIEW, Uri.parse("https://play.google.com/store/apps/details?id=com.tailscale.ipn"))
                    runCatching { ctx.startActivity(i) }
                        .onFailure { Remote.say("Install Tailscale from your app store") }
                }
                LinkKind.REVOKED -> GoldButton("Pair again", minHeight = 38.dp, onClick = onPairAgain)
                else -> Unit
            }
            if (link.kind != LinkKind.REVOKED) {
                QuietButton("Retry", minHeight = 38.dp) { Remote.retry() }
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun HeroEmptyState(
    mood: Mood,
    blindfold: Boolean,
    level: Float,
    st: AurenState,
    desk: app.auren.phone.DeskSnapshot?,
    connected: Boolean,
    talkOpening: Boolean,
    unread: Int,
    recentAsks: List<String>,
    onAsk: (String) -> Unit,
    onLoadDraft: (String) -> Unit,
    onHandsFree: () -> Unit,
    onInbox: () -> Unit,
    onDesk: () -> Unit,
) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    val haptics = LocalHapticFeedback.current
    val greeting = remember {
        when (Calendar.getInstance().get(Calendar.HOUR_OF_DAY)) {
            in 5..11 -> "Good morning"
            in 12..16 -> "Good afternoon"
            in 17..21 -> "Good evening"
            else -> "Up late"
        }
    }
    val stateWord = when {
        !connected -> "offline"
        st.awaiting -> "waiting for decision"
        talkOpening && st.state != "listening" -> "starting mic"
        st.blindfold -> "blindfold active"
        st.state == "idle" -> "ready"
        else -> st.state
    }
    val stateColor = when {
        !connected -> Au.Muted
        st.state == "listening" || st.blindfold -> Au.Holo
        st.state == "error" -> Au.Red
        st.state == "idle" -> Au.Gold
        else -> Au.Gold
    }

    Column(
        Modifier.fillMaxSize(),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        // The stage: Auren floating over a lit hologram pad, centred in whatever room the screen has.
        Column(
            Modifier.fillMaxWidth().weight(1f),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.Center,
        ) {
            HeroStage(mood = mood, level = level, blindfold = blindfold, connected = connected)
            StatusPill(
                label = stateWord,
                dotColor = stateColor,
                textColor = stateColor,
                modifier = Modifier.padding(top = 2.dp),
            )
            Text(
                if (connected) greeting else "Waiting for your PC",
                style = MaterialTheme.typography.displaySmall,
                textAlign = TextAlign.Center,
                modifier = Modifier.padding(top = 14.dp),
            )
            Text(
                if (connected) "Ask anything, hold the orb to talk, or tap a quick action." else "Auren wakes up as soon as the link is back.",
                color = Au.Dim,
                fontSize = 14.sp,
                lineHeight = 20.sp,
                textAlign = TextAlign.Center,
                modifier = Modifier.padding(top = 6.dp, start = 24.dp, end = 24.dp),
            )
            if (connected && (desk != null || st.awaiting)) {
                val activeJobs = desk?.jobs?.count { it.status.lowercase() in setOf("working", "running", "blocked") } ?: 0
                val remCount = desk?.reminders?.size ?: 0
                val factCount = if (desk?.memory?.enabled == true) desk.memory.facts else null
                FlowRow(
                    Modifier.padding(top = 14.dp, start = 8.dp, end = 8.dp),
                    horizontalArrangement = Arrangement.spacedBy(6.dp, Alignment.CenterHorizontally),
                    verticalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    if (st.awaiting) {
                        GlanceChip("Needs approval", Au.Gold, onDesk)
                    }
                    if (activeJobs > 0) {
                        GlanceChip("$activeJobs active ${if (activeJobs == 1) "job" else "jobs"}", Au.Holo, onDesk)
                    }
                    if (remCount > 0) {
                        GlanceChip("$remCount ${if (remCount == 1) "reminder" else "reminders"}", Au.Gold, onDesk)
                    }
                    if (factCount != null) {
                        GlanceChip("$factCount ${if (factCount == 1) "memory" else "memories"}", Au.CobaltLight, onDesk)
                    } else if (desk?.jobsAvailable == true && activeJobs == 0) {
                        GlanceChip("Agents idle", Au.Green, onDesk)
                    }
                    if (desk != null && desk.routines.isNotEmpty()) {
                        GlanceChip(
                            "${desk.routines.size} ${if (desk.routines.size == 1) "routine" else "routines"}",
                            Au.Dim,
                            onDesk,
                        )
                    }
                }
            }
        }

        // Actionable starter deck
        Column(Modifier.fillMaxWidth().padding(bottom = 10.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            if (unread > 0) {
                GlassCard(
                    modifier = Modifier.clip(RoundedCornerShape(20.dp)).clickable(onClick = onInbox),
                    background = Au.Raised,
                    borderTop = Au.Gold.copy(alpha = 0.7f),
                    padding = PaddingValues(horizontal = 12.dp, vertical = 10.dp),
                ) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        IconWell(Icons.Filled.Email, Au.Gold, size = 34.dp)
                        Text(
                            "$unread new ${if (unread == 1) "item" else "items"} in Inbox from your PC",
                            color = Au.Text,
                            fontSize = 13.5.sp,
                            fontWeight = FontWeight.Medium,
                            modifier = Modifier.weight(1f).padding(start = 12.dp),
                        )
                        Caps("Open", Au.Gold, size = 10)
                    }
                }
            }

            // 2x2 Action Grid
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                StarterCard(
                    title = "Brief me",
                    subtitle = "Reminders & desk summary",
                    icon = AuIcons.Spark,
                    tint = Au.Gold,
                    enabled = connected,
                    modifier = Modifier.weight(1f),
                ) {
                    haptics.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                    onAsk("Brief me")
                }
                StarterCard(
                    title = "Desk Hub",
                    subtitle = "Jobs, routines & memory",
                    icon = AuIcons.Terminal,
                    tint = Au.CobaltLight,
                    enabled = true,
                    modifier = Modifier.weight(1f),
                    onClick = onDesk,
                )
            }
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                StarterCard(
                    title = "Hands-free",
                    subtitle = "Continuous voice turns",
                    icon = AuIcons.Wave,
                    tint = Au.Holo,
                    enabled = connected,
                    modifier = Modifier.weight(1f),
                ) {
                    haptics.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                    onHandsFree()
                }
                StarterCard(
                    title = "Send clipboard",
                    subtitle = "Copied text to desk",
                    icon = AuIcons.Paste,
                    tint = Au.Green,
                    enabled = connected,
                    modifier = Modifier.weight(1f),
                ) {
                    val clip = ctx.getSystemService(ClipboardManager::class.java)
                        ?.primaryClip?.getItemAt(0)?.coerceToText(ctx)?.toString().orEmpty().trim()
                    if (clip.isEmpty()) {
                        Remote.say("Phone clipboard is empty")
                    } else {
                        scope.launch {
                            val res = Remote.share(Remote.newId(), "text", "clipboard", clip, "")
                            Remote.say(if (res == "ok") "Sent to PC clipboard" else res.removePrefix("error: "))
                        }
                    }
                }
            }

            if (recentAsks.isNotEmpty()) {
                FlowRow(
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                    verticalArrangement = Arrangement.spacedBy(4.dp),
                ) {
                    recentAsks.take(3).forEach { prompt ->
                        AssistChip(
                            onClick = { onLoadDraft(prompt) },
                            enabled = connected,
                            leadingIcon = {
                                Icon(AuIcons.ArrowDown, null, tint = Au.Muted, modifier = Modifier.size(12.dp).graphicsLayer { rotationZ = 135f })
                            },
                            label = {
                                Text(
                                    prompt,
                                    color = if (connected) Au.Dim else Au.Faint,
                                    fontSize = 12.sp,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis,
                                    modifier = Modifier.widthIn(max = 220.dp),
                                )
                            },
                            shape = RoundedCornerShape(50),
                            colors = AssistChipDefaults.assistChipColors(containerColor = Au.Glass.copy(alpha = 0.8f)),
                            border = BorderStroke(1.dp, Au.Edge),
                        )
                    }
                }
            }
        }
    }
}

/**
 * The hero: the full desktop Auren over a hologram pad. The pad and the halo behind him take the mood's colour,
 * so the whole stage reads at a glance: cobalt idle, cyan listening, gold busy, red broken, dark offline.
 */
@Composable
private fun HeroStage(mood: Mood, level: Float, blindfold: Boolean, connected: Boolean) {
    val tint by animateColorAsState(mood.tint(), tween(700), label = "stageTint")
    val on by animateFloatAsState(if (connected) 1f else 0.35f, tween(700), label = "stageOn")
    val clock = rememberInfiniteTransition(label = "pad")
    val sweep by clock.animateFloat(0f, 1f, infiniteRepeatable(tween(3600, easing = LinearEasing)), label = "sweep")
    Box(Modifier.size(width = 320.dp, height = 260.dp), contentAlignment = Alignment.Center) {
        Canvas(Modifier.fillMaxSize()) {
            val cx = size.width / 2
            // a halo behind him
            drawCircle(
                Brush.radialGradient(listOf(tint.copy(alpha = 0.26f * on), tint.copy(alpha = 0.06f * on), Color.Transparent), Offset(cx, size.height * 0.42f), size.width * 0.48f),
                size.width * 0.48f, Offset(cx, size.height * 0.42f),
            )
            // the hologram pad under him: a lit ellipse, two rings, and a slow sweep of light around the rim
            val padY = size.height * 0.93f
            val pw = size.width * 0.56f
            val ph = pw * 0.2f
            drawOval(
                Brush.radialGradient(listOf(tint.copy(alpha = 0.34f * on), Color.Transparent), Offset(cx, padY), pw / 2),
                Offset(cx - pw / 2, padY - ph / 2), Size(pw, ph),
            )
            drawOval(tint.copy(alpha = 0.32f * on), Offset(cx - pw * 0.42f, padY - ph * 0.42f), Size(pw * 0.84f, ph * 0.84f), style = Stroke(1.2.dp.toPx()))
            drawOval(tint.copy(alpha = 0.16f * on), Offset(cx - pw * 0.28f, padY - ph * 0.28f), Size(pw * 0.56f, ph * 0.56f), style = Stroke(1.dp.toPx()))
            drawArc(
                tint.copy(alpha = 0.75f * on), sweep * 360f, 60f, false,
                Offset(cx - pw * 0.42f, padY - ph * 0.42f), Size(pw * 0.84f, ph * 0.84f),
                style = Stroke(2.dp.toPx(), cap = StrokeCap.Round),
            )
        }
        Visor(mood, level, Modifier.fillMaxSize(), framing = Framing.COMPANION, blindfold = blindfold)
    }
}

@Composable
private fun GlanceChip(label: String, tint: Color, onClick: () -> Unit) {
    Surface(
        onClick = onClick,
        shape = RoundedCornerShape(50),
        color = tint.copy(alpha = 0.1f),
        border = BorderStroke(1.dp, tint.copy(alpha = 0.18f)),
    ) {
        Row(
            Modifier.padding(start = 8.dp, end = 11.dp, top = 6.dp, bottom = 6.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            GlowDot(tint, size = 11.dp)
            Spacer(Modifier.width(5.dp))
            Text(label, color = Au.Text, fontSize = 12.sp, fontWeight = FontWeight.Medium, maxLines = 1)
        }
    }
}

@Composable
private fun StarterCard(
    title: String,
    subtitle: String,
    icon: ImageVector,
    tint: Color,
    enabled: Boolean,
    modifier: Modifier = Modifier,
    onClick: () -> Unit,
) {
    val shape = RoundedCornerShape(22.dp)
    Column(
        modifier
            .auSurface(shape, if (enabled) Au.Raised.copy(alpha = 0.82f) else Au.Glass.copy(alpha = 0.5f))
            .clickable(enabled = enabled, onClick = onClick)
            .drawBehind {
                // the card catches a little of its icon's colour in the top-left corner
                if (enabled) drawCircle(
                    Brush.radialGradient(listOf(tint.copy(alpha = 0.16f), Color.Transparent), Offset(0f, 0f), size.width * 0.7f),
                    size.width * 0.7f, Offset(0f, 0f),
                )
            }
            .padding(14.dp),
    ) {
        IconWell(icon, tint, size = 38.dp, enabled = enabled)
        Text(
            title,
            color = if (enabled) Au.Text else Au.Faint,
            fontSize = 15.sp,
            fontWeight = FontWeight.SemiBold,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
            modifier = Modifier.padding(top = 12.dp),
        )
        Text(
            subtitle,
            color = if (enabled) Au.Muted else Au.Faint,
            fontSize = 12.sp,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
            modifier = Modifier.padding(top = 2.dp),
        )
    }
}

@Composable
private fun ConversationList(
    lines: List<Line>,
    pcName: String,
    connected: Boolean,
    onAsk: (String) -> Unit,
    onAskAgain: (String) -> Unit,
    onLoadDraft: (String) -> Unit,
    onSpeak: (String) -> Unit,
) {
    val listState = rememberLazyListState()
    val scope = rememberCoroutineScope()
    val lastId = lines.lastOrNull()?.id
    var followBottom by remember { mutableStateOf(true) }
    var trackedCount by remember { mutableLongStateOf(0L) }
    var unseenBelow by remember { mutableStateOf(false) }

    LaunchedEffect(listState) {
        snapshotFlow {
            val info = listState.layoutInfo
            val total = info.totalItemsCount
            val lastVisible = info.visibleItemsInfo.lastOrNull()
            val nearBottom = total == 0 || (lastVisible != null &&
                lastVisible.index >= total - 1 &&
                lastVisible.offset + lastVisible.size <= info.viewportEndOffset + 72)
            total.toLong() to nearBottom
        }.collect { (total, nearBottom) ->
            // Ignore the first recomposition after insertion before LaunchedEffect(lastId) scrolls.
            if (total == trackedCount) followBottom = nearBottom
            if (nearBottom) unseenBelow = false
        }
    }

    LaunchedEffect(lastId, lines.size) {
        if (lines.isEmpty()) {
            trackedCount = 0L
            return@LaunchedEffect
        }
        val last = lines.last()
        val lastVisibleIndex = listState.layoutInfo.visibleItemsInfo.lastOrNull()?.index ?: -1
        val prevWasVisible = lastVisibleIndex >= lines.lastIndex - 1
        if (followBottom || prevWasVisible || last.who == Who.YOU) {
            listState.animateScrollToItem(lines.lastIndex)
            followBottom = true
            unseenBelow = false
        } else {
            unseenBelow = true
        }
        trackedCount = lines.size.toLong()
    }

    val latestAurenId = remember(lines) { lines.lastOrNull { it.who == Who.AUREN }?.id }
    val ctx = LocalContext.current

    Column(Modifier.fillMaxSize()) {
        LazyColumn(
            modifier = Modifier.weight(1f).fillMaxWidth(),
            state = listState,
            contentPadding = PaddingValues(top = 6.dp, bottom = 12.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            itemsIndexed(lines, key = { _, line -> line.id }) { idx, line ->
                val prev = lines.getOrNull(idx - 1)
                val showTimeHeader = prev == null || (line.at > 0 && prev.at > 0 && line.at - prev.at > 5 * 60_000L)
                if (showTimeHeader && line.at > 0) {
                    val label = remember(line.at) {
                        DateFormat.getTimeFormat(ctx).format(Date(line.at))
                    }
                    Row(Modifier.fillMaxWidth().padding(vertical = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                        Box(Modifier.weight(1f).height(1.dp).background(Brush.horizontalGradient(listOf(Color.Transparent, Au.EdgeBright))))
                        Caps(label, Au.Muted, size = 9, modifier = Modifier.padding(horizontal = 10.dp))
                        Box(Modifier.weight(1f).height(1.dp).background(Brush.horizontalGradient(listOf(Au.EdgeBright, Color.Transparent))))
                    }
                }

                when (line.who) {
                    Who.YOU -> UserBubble(
                        line = line,
                        pcName = pcName,
                        connected = connected,
                        onCopy = { copyText(ctx, line.text) },
                        onReuse = { onLoadDraft(line.text) },
                        onAskAgain = { onAskAgain(line.id) },
                    )
                    Who.AUREN -> {
                        val reqId = line.id.removePrefix("r-")
                        val prevPrompt = remember(lines, idx, reqId) {
                            lines.find { it.id == reqId && it.who == Who.YOU }?.text
                                ?: (idx - 1 downTo 0).firstNotNullOfOrNull { k ->
                                    lines[k].takeIf { it.who == Who.YOU }?.text
                                }
                        }
                        AurenReplyCard(
                            line = line,
                            showActions = line.id == latestAurenId,
                            connected = connected,
                            onCopy = { copyText(ctx, line.text) },
                            onSpeak = { onSpeak(line.text) },
                            onRetry = prevPrompt?.let { p -> { onAsk(p) } },
                            onShare = { shareText(ctx, line.text) },
                        )
                    }
                    Who.NOTE -> NotePill(line.text)
                }
            }
        }

        if (unseenBelow) {
            Box(Modifier.fillMaxWidth().padding(vertical = 4.dp), contentAlignment = Alignment.Center) {
                Surface(
                    onClick = {
                        unseenBelow = false
                        followBottom = true
                        if (lines.isNotEmpty()) scope.launch { listState.animateScrollToItem(lines.lastIndex) }
                    },
                    shape = RoundedCornerShape(50),
                    color = Au.Overlay,
                    border = BorderStroke(1.dp, Au.Gold.copy(alpha = 0.55f)),
                    shadowElevation = 6.dp,
                ) {
                    Row(
                        Modifier.padding(horizontal = 12.dp, vertical = 6.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Icon(AuIcons.ArrowDown, null, tint = Au.Gold, modifier = Modifier.size(14.dp))
                        Spacer(Modifier.width(5.dp))
                        Caps("New reply", Au.Gold, size = 10)
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalFoundationApi::class)
@Composable
private fun UserBubble(
    line: Line,
    pcName: String,
    connected: Boolean,
    onCopy: () -> Unit,
    onReuse: () -> Unit,
    onAskAgain: () -> Unit,
) {
    var menu by remember { mutableStateOf(false) }
    var expandLiveSteps by remember { mutableStateOf(false) }
    val bubble = RoundedCornerShape(22.dp, 22.dp, 6.dp, 22.dp)
    Column(Modifier.fillMaxWidth().padding(start = 40.dp), horizontalAlignment = Alignment.End) {
        Box {
            Column(
                Modifier
                    .widthIn(max = 310.dp)
                    .clip(bubble)
                    .background(Brush.verticalGradient(listOf(Color(0xFF213761), Color(0xFF172848))))
                    .drawBehind {
                        // a cool specular rim along the top edge, like the PC's glass panels
                        drawRect(
                            Brush.verticalGradient(listOf(Color.White.copy(alpha = 0.10f), Color.Transparent), 0f, 18.dp.toPx()),
                        )
                    }
                    .then(
                        if (line.delivery == Delivery.UNKNOWN) Modifier.border(1.dp, Au.Gold.copy(alpha = 0.6f), bubble)
                        else Modifier,
                    )
                    .combinedClickable(
                        onClick = {},
                        onLongClick = { menu = true },
                    )
                    .padding(horizontal = 15.dp, vertical = 11.dp),
            ) {
                Text(
                    line.text,
                    color = if (line.waiting) Au.Dim else Au.Text,
                    fontSize = 15.sp,
                    lineHeight = 21.sp,
                )
            }
            DropdownMenu(expanded = menu, onDismissRequest = { menu = false }, containerColor = Au.Overlay) {
                DropdownMenuItem(text = { Text("Copy", color = Au.Text) }, onClick = { menu = false; onCopy() })
                DropdownMenuItem(text = { Text("Edit & resend", color = Au.Text) }, onClick = { menu = false; onReuse() })
            }
        }

        // Delivery indicator
        when {
            line.delivery == Delivery.UNKNOWN -> {
                Row(
                    Modifier.padding(top = 5.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    Text("Outcome unknown", color = Au.Gold, fontSize = 11.5.sp)
                    if (connected) {
                        Surface(
                            onClick = onAskAgain,
                            shape = RoundedCornerShape(50),
                            color = Au.Gold.copy(alpha = 0.16f),
                        ) {
                            Caps("Ask again", Au.Gold, size = 9, modifier = Modifier.padding(horizontal = 11.dp, vertical = 5.dp))
                        }
                    }
                }
            }
            line.waiting -> {
                val activeStep = line.steps.lastOrNull()
                if (activeStep != null) {
                    Column(Modifier.padding(top = 6.dp), horizontalAlignment = Alignment.End) {
                        Row(
                            Modifier
                                .clip(RoundedCornerShape(50))
                                .background(Au.Gold.copy(alpha = 0.10f))
                                .clickable { expandLiveSteps = !expandLiveSteps }
                                .padding(start = 9.dp, end = 7.dp, top = 5.dp, bottom = 5.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            PulsingDot(Au.Gold, size = 6.dp)
                            Spacer(Modifier.width(7.dp))
                            Text(
                                "${activeStep.label.ifBlank { activeStep.tool }} · ${line.steps.size}",
                                color = Au.Text.copy(alpha = 0.85f),
                                fontSize = 11.5.sp,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis,
                                modifier = Modifier.widthIn(max = 240.dp),
                            )
                            Spacer(Modifier.width(3.dp))
                            Icon(
                                if (expandLiveSteps) Icons.Filled.KeyboardArrowDown
                                else Icons.AutoMirrored.Filled.KeyboardArrowRight,
                                null,
                                tint = Au.Gold.copy(alpha = 0.8f),
                                modifier = Modifier.size(14.dp),
                            )
                        }
                        AnimatedVisibility(visible = expandLiveSteps) {
                            StepTimeline(
                                line.steps,
                                live = true,
                                modifier = Modifier
                                    .padding(top = 6.dp)
                                    .widthIn(max = 310.dp)
                                    .auSurface(RoundedCornerShape(16.dp), Au.Glass.copy(alpha = 0.9f))
                                    .padding(horizontal = 12.dp, vertical = 10.dp),
                            )
                        }
                    }
                } else {
                    Row(Modifier.padding(top = 5.dp), verticalAlignment = Alignment.CenterVertically) {
                        PulsingDot(if (connected) Au.Gold else Au.Muted, size = 6.dp)
                        Spacer(Modifier.width(6.dp))
                        Text(
                            when {
                                !connected -> "Waiting for $pcName to reconnect…"
                                line.delivery == Delivery.SENDING -> "Sending…"
                                else -> "Received by $pcName · thinking…"
                            },
                            color = Au.Muted,
                            fontSize = 11.sp,
                        )
                    }
                }
            }
        }
    }
}

/** Tool steps as a vertical timeline: gold nodes joined by a rail; the newest node pulses while live. */
@Composable
private fun StepTimeline(steps: List<ActivityStep>, live: Boolean, modifier: Modifier = Modifier) {
    Column(modifier) {
        steps.forEachIndexed { i, step ->
            val first = i == 0
            val last = i == steps.lastIndex
            Row(
                Modifier.drawBehind {
                    // the rail runs through the node column (7dp in), joining this node to its neighbours
                    val x = 7.dp.toPx()
                    val nodeY = 11.dp.toPx()
                    val rail = Au.Gold.copy(alpha = 0.28f)
                    if (!first) drawLine(rail, Offset(x, 0f), Offset(x, nodeY), 2.dp.toPx())
                    if (!last) drawLine(rail, Offset(x, nodeY), Offset(x, size.height), 2.dp.toPx())
                },
            ) {
                Box(Modifier.width(14.dp).height(22.dp), contentAlignment = Alignment.Center) {
                    if (last && live) PulsingDot(Au.Gold, size = 9.dp)
                    else Box(Modifier.size(7.dp).clip(CircleShape).background(if (last) Au.Gold else Color(0xFF8A6A2C)))
                }
                Spacer(Modifier.width(9.dp))
                Text(
                    step.label.ifBlank { step.tool },
                    color = if (last) Au.Text else Au.Dim,
                    fontSize = 12.5.sp,
                    lineHeight = 17.sp,
                    modifier = Modifier.padding(top = 2.dp, bottom = if (last) 0.dp else 6.dp),
                )
            }
        }
    }
}

@OptIn(ExperimentalFoundationApi::class)
@Composable
private fun AurenReplyCard(
    line: Line,
    showActions: Boolean,
    connected: Boolean,
    onCopy: () -> Unit,
    onSpeak: () -> Unit,
    onRetry: (() -> Unit)?,
    onShare: () -> Unit,
) {
    var expandedSteps by remember { mutableStateOf(false) }
    var menu by remember { mutableStateOf(false) }
    var showBar by remember(showActions) { mutableStateOf(showActions) }
    val ctx = LocalContext.current
    val shape = RoundedCornerShape(6.dp, 22.dp, 22.dp, 22.dp)

    Column(Modifier.fillMaxWidth().padding(end = 12.dp)) {
        // Byline: who's talking, and how much work went into it
        Row(Modifier.padding(start = 2.dp, bottom = 6.dp), verticalAlignment = Alignment.CenterVertically) {
            Box(
                Modifier
                    .size(20.dp)
                    .clip(CircleShape)
                    .background(Brush.radialGradient(listOf(Au.Gold.copy(alpha = 0.35f), Au.Cobalt.copy(alpha = 0.25f)))),
                contentAlignment = Alignment.Center,
            ) {
                Text("A", color = Au.Gold, fontFamily = Mono, fontWeight = FontWeight.Bold, fontSize = 10.sp)
            }
            Spacer(Modifier.width(7.dp))
            Caps("Auren", Au.Gold, size = 9)
            if (line.steps.isNotEmpty()) {
                Spacer(Modifier.width(8.dp))
                Row(
                    Modifier
                        .clip(RoundedCornerShape(50))
                        .background(if (expandedSteps) Au.Gold.copy(alpha = 0.14f) else Au.Interactive.copy(alpha = 0.6f))
                        .clickable { expandedSteps = !expandedSteps }
                        .padding(start = 8.dp, end = 5.dp, top = 3.dp, bottom = 3.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Icon(AuIcons.Terminal, null, tint = Au.Gold, modifier = Modifier.size(11.dp))
                    Spacer(Modifier.width(5.dp))
                    Caps(
                        "${line.steps.size} ${if (line.steps.size == 1) "step" else "steps"}",
                        if (expandedSteps) Au.Gold else Au.Dim,
                        size = 9,
                    )
                    Icon(
                        if (expandedSteps) Icons.Filled.KeyboardArrowDown else Icons.AutoMirrored.Filled.KeyboardArrowRight,
                        null,
                        tint = Au.Muted,
                        modifier = Modifier.size(14.dp),
                    )
                }
            }
        }
        if (line.steps.isNotEmpty()) {
            AnimatedVisibility(visible = expandedSteps) {
                StepTimeline(
                    line.steps,
                    live = false,
                    modifier = Modifier
                        .padding(start = 8.dp, bottom = 8.dp)
                        .fillMaxWidth()
                        .auSurface(RoundedCornerShape(16.dp), Au.Glass.copy(alpha = 0.9f))
                        .padding(horizontal = 12.dp, vertical = 10.dp),
                )
            }
        }

        Box {
            Row(
                Modifier
                    .fillMaxWidth()
                    .auSurface(shape, Au.Glass.copy(alpha = 0.72f))
                    .combinedClickable(
                        onClick = { if (!showActions) showBar = !showBar },
                        onLongClick = { menu = true },
                    )
                    .drawBehind {
                        // the editorial ribbon: gold fading into cobalt down the left edge
                        drawRect(
                            Brush.verticalGradient(listOf(Au.Gold, Au.Cobalt.copy(alpha = 0.5f), Color.Transparent)),
                            topLeft = Offset(0f, 0f),
                            size = Size(3.dp.toPx(), size.height),
                        )
                    }
                    .padding(start = 16.dp, end = 14.dp, top = 12.dp, bottom = 12.dp),
            ) {
                RichText(line.text, Modifier.weight(1f))
            }

            DropdownMenu(expanded = menu, onDismissRequest = { menu = false }, containerColor = Au.Overlay) {
                DropdownMenuItem(text = { Text("Copy", color = Au.Text) }, onClick = { menu = false; onCopy() })
                DropdownMenuItem(text = { Text("Speak aloud", color = Au.Text) }, onClick = { menu = false; onSpeak() })
                if (onRetry != null && connected) {
                    DropdownMenuItem(text = { Text("Retry", color = Au.Text) }, onClick = { menu = false; onRetry() })
                }
                DropdownMenuItem(text = { Text("Share", color = Au.Text) }, onClick = { menu = false; onShare() })
            }
        }

        AnimatedVisibility(visible = showBar) {
            Row(
                Modifier.padding(start = 4.dp, top = 6.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(4.dp),
            ) {
                SmallActionIcon(AuIcons.Copy, "Copy", onCopy)
                SmallActionIcon(AuIcons.Speaker, "Speak aloud", onSpeak)
                if (onRetry != null && connected) {
                    SmallActionIcon(Icons.Filled.Refresh, "Retry", onRetry)
                }
                SmallActionIcon(Icons.Filled.Share, "Share", onShare)
                if (line.at > 0) {
                    Text(
                        DateFormat.getTimeFormat(ctx).format(Date(line.at)),
                        color = Au.Muted,
                        fontSize = 11.sp,
                        modifier = Modifier.padding(start = 6.dp),
                    )
                }
            }
        }
    }
}

@Composable
private fun SmallActionIcon(icon: ImageVector, label: String, onClick: () -> Unit) {
    Surface(onClick = onClick, shape = CircleShape, color = Au.Interactive.copy(alpha = 0.55f), modifier = Modifier.size(32.dp)) {
        Box(contentAlignment = Alignment.Center) {
            Icon(icon, label, tint = Au.Dim, modifier = Modifier.size(15.dp))
        }
    }
}

@Composable
private fun NotePill(text: String) {
    Box(Modifier.fillMaxWidth(), contentAlignment = Alignment.Center) {
        Text(
            text,
            color = Au.Dim,
            fontSize = 12.sp,
            textAlign = TextAlign.Center,
            modifier = Modifier
                .clip(RoundedCornerShape(50))
                .background(Au.Interactive.copy(alpha = 0.45f))
                .padding(horizontal = 13.dp, vertical = 6.dp),
        )
    }
}

@Composable
private fun ApprovalCard(question: String, ask: String, until: Double) {
    val haptics = LocalHapticFeedback.current
    var remaining by remember(until) { mutableLongStateOf(0L) }
    LaunchedEffect(until) {
        if (until <= 0.0) {
            remaining = 0L
            return@LaunchedEffect
        }
        while (true) {
            val left = (until - System.currentTimeMillis() / 1000.0).toLong().coerceAtLeast(0L)
            remaining = left
            if (left <= 0L) break
            delay(1000L)
        }
    }

    GlassCard(
        modifier = Modifier
            .padding(top = 6.dp, bottom = 4.dp)
            .drawBehind {
                drawCircle(
                    Brush.radialGradient(listOf(Au.Gold.copy(alpha = 0.16f), Color.Transparent), Offset(size.width * 0.15f, 0f), size.width * 0.6f),
                    size.width * 0.6f, Offset(size.width * 0.15f, 0f),
                )
            },
        background = Au.Raised,
        borderTop = Au.Gold.copy(alpha = 0.85f),
        borderBottom = Au.Gold.copy(alpha = 0.25f),
        shape = RoundedCornerShape(24.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            MiniVisor(Mood.AWAITING, 0f, Modifier.size(34.dp))
            Spacer(Modifier.width(10.dp))
            Caps("Auren asks", Au.Gold, Modifier.weight(1f), size = 10)
            if (remaining > 0) {
                StatusPill("${remaining / 60}:%02d".format(remaining % 60), Au.Gold, textColor = Au.Dim)
            }
        }
        Text(
            question.ifBlank { "Go ahead?" },
            color = Au.Text,
            fontSize = 16.sp,
            lineHeight = 22.sp,
            fontWeight = FontWeight.Medium,
            modifier = Modifier.padding(top = 10.dp),
        )
        Row(
            Modifier.fillMaxWidth().padding(top = 14.dp),
            horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            QuietButton(
                "No",
                modifier = Modifier.weight(1f),
                minHeight = 50.dp,
            ) {
                haptics.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                Remote.answer(false, ask)
            }
            GoldButton(
                "Yes",
                modifier = Modifier.weight(1f),
                minHeight = 50.dp,
            ) {
                haptics.performHapticFeedback(HapticFeedbackType.LongPress)
                Remote.answer(true, ask)
            }
        }
    }
}

@Composable
private fun LiveStrip(
    connected: Boolean,
    st: AurenState,
    liveSteps: List<ActivityStep>,
    talk: Talk?,
    mood: Mood,
    level: Float,
    showCompanion: Boolean,
) {
    val conversation by Remote.conversation.collectAsStateWithLifecycle()
    val speaking by Remote.speaker.speaking.collectAsStateWithLifecycle()
    val visible = connected && (st.active || st.state == "error" || conversation || speaking || talk != null || liveSteps.isNotEmpty())
    var elapsed by remember(st.since, st.state) { mutableLongStateOf(0L) }
    LaunchedEffect(visible, st.since, st.active) {
        if (!visible || !st.active || st.since <= 0.0) {
            elapsed = 0L
            return@LaunchedEffect
        }
        while (true) {
            elapsed = ((System.currentTimeMillis() / 1000.0) - st.since).toLong().coerceAtLeast(0L)
            delay(1000L)
        }
    }

    AnimatedVisibility(visible = visible, enter = expandVertically() + fadeIn(), exit = shrinkVertically() + fadeOut()) {
        val lastStep = liveSteps.lastOrNull()
        val label = when {
            st.state == "error" -> st.detail.ifBlank { "Error" }
            st.state == "listening" -> st.detail.ifBlank { "Listening…" }
            st.state in setOf("thinking", "working") -> lastStep?.label?.ifBlank { st.tool.ifBlank { st.detail } }
                ?: st.tool.ifBlank { st.detail.ifBlank { "Thinking…" } }
            speaking -> "Speaking reply…"
            talk != null -> "Hearing you on this phone…"
            conversation -> "Hands-free on · listening after replies"
            st.origin == "desk" -> "At the desk · ${st.detail.ifBlank { st.state }}"
            else -> st.detail.ifBlank { st.state }
        }
        val tint = when {
            st.state == "error" -> Au.Red
            st.state == "listening" || conversation || talk != null -> Au.Holo
            else -> Au.Gold
        }
        val shape = RoundedCornerShape(if (showCompanion) 24.dp else 18.dp)
        Row(
            Modifier
                .fillMaxWidth()
                .padding(top = 4.dp, bottom = 4.dp)
                .auSurface(shape, Au.Glass.copy(alpha = 0.86f), accent = tint.copy(alpha = 0.45f), accentBottom = tint.copy(alpha = 0.08f))
                .drawBehind {
                    // the companion's light spills into the strip
                    drawCircle(
                        Brush.radialGradient(listOf(tint.copy(alpha = 0.18f), Color.Transparent), Offset(size.height * 0.6f, size.height / 2), size.height * 1.4f),
                        size.height * 1.4f, Offset(size.height * 0.6f, size.height / 2),
                    )
                }
                .padding(start = if (showCompanion) 2.dp else 12.dp, end = 6.dp, top = if (showCompanion) 0.dp else 8.dp, bottom = if (showCompanion) 0.dp else 8.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            if (showCompanion) {
                // The live companion: the same Auren as the hero, small, doing what the PC is doing right now.
                Visor(
                    mood,
                    level,
                    Modifier.size(64.dp),
                    framing = Framing.COMPANION,
                    blindfold = st.blindfold,
                )
                Spacer(Modifier.width(4.dp))
                Column(Modifier.weight(1f).padding(vertical = 10.dp)) {
                    Caps(mood.label(), tint, size = 10)
                    Text(
                        label,
                        color = if (st.state == "listening") Au.Text else Au.Dim,
                        fontSize = 13.sp,
                        fontStyle = if (st.state == "listening") FontStyle.Italic else FontStyle.Normal,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.padding(top = 2.dp),
                    )
                }
            } else {
                PulsingDot(tint, size = 8.dp)
                Spacer(Modifier.width(9.dp))
                Text(
                    label,
                    color = if (st.state == "listening") Au.Text else Au.Dim,
                    fontSize = 12.5.sp,
                    fontStyle = if (st.state == "listening") FontStyle.Italic else FontStyle.Normal,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.weight(1f),
                )
            }
            if (elapsed > 0 && st.active) {
                Text(
                    "%d:%02d".format(elapsed / 60, elapsed % 60),
                    color = Au.Muted,
                    fontFamily = Mono,
                    fontSize = 11.sp,
                    modifier = Modifier.padding(start = 8.dp),
                )
            }
            if (talk == null && (st.active || speaking)) {
                Surface(
                    onClick = { if (st.active) Remote.cancel() else Remote.hush() },
                    shape = RoundedCornerShape(50),
                    color = Au.Red.copy(alpha = 0.14f),
                    modifier = Modifier.padding(start = 8.dp).defaultMinSize(minHeight = 32.dp),
                ) {
                    Box(contentAlignment = Alignment.Center, modifier = Modifier.padding(horizontal = 12.dp, vertical = 7.dp)) {
                        Caps("Stop", Au.Red, size = 10)
                    }
                }
            }
        }
    }
}

@Composable
private fun Dock(
    connected: Boolean,
    st: AurenState,
    talk: Talk?,
    level: Float,
    draft: String,
    onDraftChange: (String) -> Unit,
    onSend: (String) -> Unit,
    askMic: (() -> Unit) -> Unit,
) {
    val busy = connected && st.active && st.origin == "desk"
    val stoppable = connected && (talk != null || (st.active && st.origin != "desk") || st.state in setOf("thinking", "working"))
    val speaking by Remote.speaker.speaking.collectAsStateWithLifecycle()
    val conversation by Remote.conversation.collectAsStateWithLifecycle()
    val haptics = LocalHapticFeedback.current
    val keyboard = LocalSoftwareKeyboardController.current
    val focusManager = LocalFocusManager.current
    val holdingNonHandsFree = talk != null && !talk.handsFree
    var slidingToCancel by remember(holdingNonHandsFree) { mutableStateOf(false) }
    val sendNow: () -> Unit = {
        val t = draft
        if (t.isNotBlank()) {
            haptics.performHapticFeedback(HapticFeedbackType.TextHandleMove)
            keyboard?.hide()
            focusManager.clearFocus()
            onSend(t)
        }
    }

    // The composer: one frosted capsule holding hands-free, the text field and the Talk orb.
    Box(
        Modifier
            .fillMaxWidth()
            .padding(top = 6.dp, bottom = 10.dp)
            .auSurface(RoundedCornerShape(32.dp), Au.Raised.copy(alpha = 0.88f))
            .padding(5.dp),
    ) {
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.Bottom, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            if (holdingNonHandsFree) {
                HoldingWaveformBar(level = level, cancelling = slidingToCancel, modifier = Modifier.weight(1f))
            } else {
                // Left: 48dp Hands-free icon toggle (never clips text like "HANDS-F")
                val hfEnabled = connected && (conversation || (talk == null && !busy && !st.active))
                val hfDesc = if (conversation) "Hands-free on. Tap to turn off." else "Start hands-free voice conversation"
                Surface(
                    onClick = {
                        haptics.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                        if (conversation) Remote.stopConversation() else askMic { Remote.startConversation() }
                    },
                    enabled = hfEnabled,
                    shape = CircleShape,
                    color = if (conversation) Au.Holo.copy(alpha = 0.2f) else Au.Interactive.copy(alpha = if (hfEnabled) 0.7f else 0.3f),
                    border = if (conversation) BorderStroke(1.5.dp, Au.Holo) else null,
                    modifier = Modifier
                        .size(50.dp)
                        .semantics {
                            contentDescription = hfDesc
                            stateDescription = if (conversation) "On" else "Off"
                        },
                ) {
                    Box(contentAlignment = Alignment.Center) {
                        Icon(
                            AuIcons.Wave,
                            contentDescription = null,
                            tint = when {
                                !hfEnabled -> Au.Faint
                                conversation -> Au.Holo
                                else -> Au.Dim
                            },
                            modifier = Modifier.size(22.dp),
                        )
                    }
                }

                // Middle: Expanding composer with persisted draft & inline Send icon
                OutlinedTextField(
                    value = draft,
                    onValueChange = onDraftChange,
                    placeholder = { Text("Ask Auren…", color = Au.Muted, fontSize = 14.5.sp) },
                    modifier = Modifier
                        .weight(1f)
                        .onPreviewKeyEvent { ev ->
                            if (ev.type == KeyEventType.KeyDown && ev.key == Key.Enter && !ev.isShiftPressed && draft.isNotBlank()) {
                                sendNow()
                                true
                            } else false
                        },
                    shape = RoundedCornerShape(25.dp),
                    textStyle = MaterialTheme.typography.bodyLarge.copy(fontSize = 15.sp),
                    maxLines = 4,
                    keyboardOptions = KeyboardOptions(imeAction = ImeAction.Send),
                    keyboardActions = KeyboardActions(onSend = { sendNow() }),
                    trailingIcon = if (draft.isNotBlank()) {
                        {
                            IconButton(onClick = sendNow) {
                                Icon(Icons.AutoMirrored.Filled.Send, "Send", tint = Au.Gold)
                            }
                        }
                    } else null,
                    colors = OutlinedTextFieldDefaults.colors(
                        focusedBorderColor = Au.Gold.copy(alpha = 0.45f),
                        unfocusedBorderColor = Color.Transparent,
                        disabledBorderColor = Color.Transparent,
                        focusedContainerColor = Au.Night.copy(alpha = 0.35f),
                        unfocusedContainerColor = Color.Transparent,
                        cursorColor = Au.Gold,
                        focusedTextColor = Au.Text,
                        unfocusedTextColor = Au.Text,
                    ),
                )
            }

            // Right: 50dp Talk (kept mounted during hold so pointerInput stays alive) OR Stop when idle-busy
            if ((stoppable || speaking) && talk == null) {
                Surface(
                    onClick = {
                        haptics.performHapticFeedback(HapticFeedbackType.LongPress)
                        if (stoppable) Remote.cancel() else Remote.hush()
                    },
                    shape = CircleShape,
                    color = Color.Transparent,
                    modifier = Modifier.size(52.dp).semantics { contentDescription = "Stop Auren" },
                ) {
                    Box(
                        Modifier.fillMaxSize().background(
                            Brush.radialGradient(listOf(Au.Red.copy(alpha = 0.55f), Au.Red.copy(alpha = 0.22f), Au.Red.copy(alpha = 0.1f))),
                        ),
                        contentAlignment = Alignment.Center,
                    ) {
                        Icon(AuIcons.Stop, null, tint = Color.White, modifier = Modifier.size(20.dp))
                    }
                }
            } else {
                TalkButton(
                    enabled = connected && !busy && (talk != null || !st.active),
                    talk = talk,
                    level = level,
                    onSlideCancel = { slidingToCancel = it },
                    askMic = askMic,
                )
            }
        }
    }
}

@Composable
private fun TalkButton(
    enabled: Boolean,
    talk: Talk?,
    level: Float,
    onSlideCancel: (Boolean) -> Unit,
    askMic: (() -> Unit) -> Unit,
) {
    val on = talk != null
    val enabledNow by rememberUpdatedState(enabled)
    val talkNow by rememberUpdatedState(talk)
    val slideNow by rememberUpdatedState(onSlideCancel)
    val haptics = LocalHapticFeedback.current
    val ctx = LocalContext.current
    val density = LocalDensity.current
    val cancelThresholdPx = with(density) { 72.dp.toPx() }
    val lv by animateFloatAsState(if (on) level else 0f, tween(90), label = "lv")
    val onness by animateFloatAsState(if (on) 1f else 0f, tween(220), label = "on")
    val glow = rememberInfiniteTransition(label = "orb")
    val breathe by glow.animateFloat(0f, 1f, infiniteRepeatable(tween(2400, easing = LinearEasing), RepeatMode.Reverse), label = "b")

    Box(
        contentAlignment = Alignment.Center,
        modifier = Modifier
            .size(52.dp)
            .clip(CircleShape)
            .semantics {
                role = Role.Button
                contentDescription = if (on) "Send voice message" else "Hold to talk"
                stateDescription = if (on) "Listening" else "Idle"
                if (on) {
                    customActions = listOf(CustomAccessibilityAction("Cancel voice") { Remote.cancel(); true })
                }
                onClick(label = if (on) "Send" else "Talk") {
                    val t = talkNow
                    if (t != null) {
                        Remote.talkStop()
                        true
                    } else if (enabledNow) {
                        askMic { Remote.talkStart(handsFree = false) }
                        true
                    } else false
                }
            }
            .pointerInput(cancelThresholdPx) {
                awaitEachGesture {
                    val down = awaitFirstDown(requireUnconsumed = false)
                    val t = talkNow
                    if (t != null) {
                        haptics.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                        Remote.talkStop()
                        return@awaitEachGesture
                    }
                    if (!enabledNow) return@awaitEachGesture
                    if (ContextCompat.checkSelfPermission(ctx, Manifest.permission.RECORD_AUDIO) !=
                        PackageManager.PERMISSION_GRANTED
                    ) {
                        // Do not auto-start a hold recording after the system dialog closes when the finger lifted.
                        askMic {}
                        return@awaitEachGesture
                    }
                    var mine: String? = null
                    haptics.performHapticFeedback(HapticFeedbackType.LongPress)
                    if (Remote.talkStart(handsFree = false)) mine = Remote.talk.value?.id
                    var cancelled = false
                    var released = false
                    slideNow(false)
                    try {
                        while (true) {
                            val event = awaitPointerEvent()
                            val change = event.changes.firstOrNull { it.id == down.id } ?: event.changes.firstOrNull()
                            if (change != null) {
                                val over = down.position.x - change.position.x > cancelThresholdPx
                                if (over != cancelled) {
                                    cancelled = over
                                    slideNow(over)
                                    if (over) haptics.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                                }
                            }
                            if (change == null || !change.pressed) {
                                released = change != null
                                break
                            }
                        }
                    } finally {
                        slideNow(false)
                        if (mine != null && Remote.talk.value?.id == mine) {
                            if (released && !cancelled) Remote.talkStop() else Remote.cancel()
                        }
                    }
                }
            },
    ) {
        // The Talk orb: a lit gold sphere at rest (breathing faintly), a holo core with voice rings while it hears you.
        Canvas(Modifier.fillMaxSize()) {
            val r = size.minDimension / 2
            val c = center
            if (!enabled && !on) {
                drawCircle(Au.Interactive.copy(alpha = 0.6f), r)
                return@Canvas
            }
            val body = lerp(Au.Gold, Au.Holo, onness)
            val deep = lerp(Au.GoldDeep, Color(0xFF1E8FB8), onness)
            val hi = lerp(Au.Led, Color(0xFFCFF4FF), onness)
            drawCircle(
                Brush.radialGradient(listOf(hi, body, deep), Offset(c.x - r * 0.3f, c.y - r * 0.4f), r * 1.5f),
                r,
            )
            // a soft inner glow that breathes at rest and swells with your voice
            drawCircle(Color.White.copy(alpha = 0.08f + 0.06f * breathe * (1 - onness) + 0.25f * lv), r * (0.45f + 0.4f * lv))
            if (on) {
                for (k in 1..2) {
                    drawCircle(Color.White.copy(alpha = (0.5f - 0.18f * k) * (0.4f + lv)), r * (0.55f + 0.18f * k + 0.2f * lv), style = Stroke(1.5.dp.toPx()))
                }
            }
            // specular cap
            drawOval(
                Brush.verticalGradient(listOf(Color.White.copy(alpha = 0.45f), Color.Transparent), c.y - r * 0.9f, c.y - r * 0.2f),
                Offset(c.x - r * 0.55f, c.y - r * 0.88f), Size(r * 1.1f, r * 0.65f),
            )
        }
        MicGlyph(if (enabled || on) Au.Ink else Au.Faint)
    }
}

@Composable
private fun HoldingWaveformBar(level: Float, cancelling: Boolean, modifier: Modifier = Modifier) {
    val clock = rememberInfiniteTransition(label = "wave")
    val phase by clock.animateFloat(0f, 1f, infiniteRepeatable(tween(900, easing = LinearEasing)), label = "p")
    val accent = if (cancelling) Au.Red else Au.Holo
    Row(
        modifier
            .height(50.dp)
            .clip(RoundedCornerShape(25.dp))
            .background(Brush.horizontalGradient(listOf(accent.copy(alpha = 0.22f), accent.copy(alpha = 0.06f))))
            .padding(horizontal = 14.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        PulsingDot(accent, size = 8.dp)
        Spacer(Modifier.width(10.dp))
        Canvas(Modifier.weight(1f).height(24.dp)) {
            val bars = 14
            val step = size.width / bars
            for (i in 0 until bars) {
                val wave = 0.25f + 0.75f * abs(sin((phase * 2 + i * 0.23f) * Math.PI).toFloat()) * (0.35f + 0.65f * level)
                val h = size.height * wave.coerceIn(0.18f, 1f)
                val x = i * step + step * 0.3f
                drawRoundRect(
                    color = accent,
                    topLeft = Offset(x, (size.height - h) / 2),
                    size = Size(step * 0.4f, h),
                    cornerRadius = CornerRadius(step * 0.2f),
                )
            }
        }
        Spacer(Modifier.width(10.dp))
        Text(
            if (cancelling) "Release to cancel" else "← Slide to cancel",
            color = if (cancelling) Au.Red else Au.Dim,
            fontSize = 11.5.sp,
            maxLines = 1,
        )
    }
}

@Composable
private fun MicGlyph(color: Color) {
    Canvas(Modifier.size(22.dp)) {
        val w = size.width
        val s = Stroke(w * 0.09f, cap = StrokeCap.Round)
        drawRoundRect(color, Offset(w * 0.36f, w * 0.06f), Size(w * 0.28f, w * 0.5f), CornerRadius(w * 0.14f))
        drawArc(color, 0f, 180f, false, Offset(w * 0.22f, w * 0.26f), Size(w * 0.56f, w * 0.48f), style = s)
        drawLine(color, Offset(w * 0.5f, w * 0.74f), Offset(w * 0.5f, w * 0.92f), w * 0.09f)
    }
}

@Composable
private fun PulsingDot(color: Color, size: androidx.compose.ui.unit.Dp) {
    val inf = rememberInfiniteTransition(label = "pulse")
    val alpha by inf.animateFloat(
        0.35f, 1f,
        infiniteRepeatable(tween(700, easing = LinearEasing), RepeatMode.Reverse),
        label = "a",
    )
    Canvas(Modifier.size(size)) {
        val r = this.size.minDimension / 2
        drawCircle(Brush.radialGradient(listOf(color.copy(alpha = 0.5f * alpha), Color.Transparent), center, r), r)
        drawCircle(color.copy(alpha = 0.4f + 0.6f * alpha), r * 0.55f)
    }
}

private fun copyText(ctx: Context, text: String) {
    ctx.getSystemService(ClipboardManager::class.java)?.setPrimaryClip(ClipData.newPlainText("Auren", text))
    Remote.say("Copied")
}

private fun shareText(ctx: Context, text: String) {
    val i = Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, text)
    runCatching { ctx.startActivity(Intent.createChooser(i, "Share")) }
}
