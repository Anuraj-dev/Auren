package app.auren.phone.ui

import androidx.activity.compose.BackHandler
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.animateContentSize
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutVertically
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.systemBarsPadding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.Send
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Close
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import app.auren.phone.AurenState
import app.auren.phone.LinkKind
import app.auren.phone.Remote
import app.auren.phone.ScreenStream
import app.auren.phone.Who

internal enum class CaptionKind { LISTENING, THINKING, SPEAKING, AWAITING, ERROR }

/** What the caption bubble says. [heard] is the user's words while Auren works on them. */
internal data class Caption(val kind: CaptionKind, val text: String, val heard: String = "")

/** The caption for [st]: [step] is the newest live step's label, [held] the last words spoken, kept a moment. */
internal fun captionOf(st: AurenState, step: String?, held: String): Caption? = when {
    st.awaiting && st.question.isNotBlank() -> Caption(CaptionKind.AWAITING, st.question)
    st.state == "listening" -> Caption(CaptionKind.LISTENING, st.detail.ifBlank { "Listening…" })
    st.state == "thinking" || st.state == "working" ->
        Caption(CaptionKind.THINKING, step?.takeIf { it.isNotBlank() } ?: st.tool.ifBlank { "Thinking…" }, st.transcript)
    st.state == "speaking" -> Caption(CaptionKind.SPEAKING, st.detail.ifBlank { held })
        .takeIf { it.text.isNotBlank() }
    st.state == "error" -> Caption(CaptionKind.ERROR, "Oops: " + st.detail.ifBlank { "something went wrong" })
    held.isNotBlank() -> Caption(CaptionKind.SPEAKING, held)
    else -> null
}

/**
 * Live mode: a quiet, hands-free conversation with Auren. Matte black, the mascot in the middle and its words
 * above it. It starts listening on entry; the dock pauses or resumes listening, types a message instead, or
 * ends the conversation. "Screen" puts the PC's screen, live, above a compact mascot.
 */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun LiveModeScreen(
    onClose: () -> Unit,
    onWatchScreen: () -> Unit,
    onOpenControls: () -> Unit,
    askMic: (() -> Unit) -> Unit,
) {
    val link by Remote.link.collectAsStateWithLifecycle()
    val st by Remote.state.collectAsStateWithLifecycle()
    val lines by Remote.lines.collectAsStateWithLifecycle()
    val caps by Remote.caps.collectAsStateWithLifecycle()
    val level by Remote.level.collectAsStateWithLifecycle()
    val conversation by Remote.conversation.collectAsStateWithLifecycle()
    val screen by ScreenStream.status.collectAsStateWithLifecycle()
    val connected = link.kind == LinkKind.CONNECTED
    val canWatch = "screen" in caps
    var watch by rememberSaveable { mutableStateOf(false) }
    var captions by rememberSaveable { mutableStateOf(true) }
    var typing by remember { mutableStateOf(false) }
    var started by rememberSaveable { mutableStateOf(false) }
    val caption = rememberCaption()
    val lastReply = remember(lines) { lines.lastOrNull { it.who == Who.AUREN }?.text?.trim().orEmpty() }
    val topReply = if (st.state == "speaking" && st.detail.isNotBlank()) st.detail else lastReply
    val centerCaption = caption?.takeIf { it.kind != CaptionKind.SPEAKING }
    val compactCaption = caption ?: lastReply.takeIf { it.isNotBlank() }?.let { Caption(CaptionKind.SPEAKING, it) }
    val mood = moodOf(st.state, st.awaiting, connected)
    val busy = st.state == "thinking" || st.state == "working" || st.state == "speaking"

    WatchScreen(active = watch && canWatch)
    // Like a call: it listens as soon as the PC is there, once per visit.
    LaunchedEffect(connected) {
        if (connected && !started) {
            started = true
            if (!Remote.conversation.value && Remote.talk.value == null) askMic { Remote.startConversation() }
        }
    }
    val stop = { Remote.cancel() }
    val exitLive: () -> Unit = {
        Remote.stopConversation()
        onClose()
    }
    BackHandler(onBack = exitLive)

    Column(Modifier.fillMaxSize().background(Live.Bg).systemBarsPadding()) {
        Row(
            Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 10.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            RoundButton("Back", exitLive) { Icon(Icons.AutoMirrored.Filled.ArrowBack, null, tint = Live.Text) }
            RoundButton("Quick controls", onOpenControls) {
                Icon(AuIcons.Tune, null, tint = Live.Text, modifier = Modifier.size(20.dp))
            }
            Spacer(Modifier.weight(1f))
            if (canWatch) {
                Toggle("Watch PC screen", watch, { watch = !watch }) { ScreenGlyph(it, Modifier.size(20.dp)) }
            }
            Toggle("Captions", captions, { captions = !captions }) { CaptionsGlyph(it, Modifier.size(20.dp)) }
        }

        Box(Modifier.weight(1f).fillMaxWidth(), contentAlignment = Alignment.Center) {
            if (watch && canWatch) {
                Column(Modifier.fillMaxSize()) {
                    ScreenVideo(
                        screen,
                        Modifier.weight(1f).fillMaxWidth().padding(horizontal = 12.dp).clip(RoundedCornerShape(20.dp)),
                        onExpand = onWatchScreen,
                    )
                    Row(
                        Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 14.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Visor(mood, level, Modifier.size(width = 104.dp, height = 80.dp), framing = Framing.BUST,
                            blindfold = st.blindfold, onTap = if (busy) stop else null)
                        Spacer(Modifier.size(12.dp))
                        Box(Modifier.weight(1f)) {
                            if (captions) Bubble(compactCaption, st.ask, busy, compact = true)
                        }
                    }
                }
            } else {
                Column(
                    Modifier.fillMaxSize().padding(horizontal = 20.dp),
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    if (captions && topReply.isNotBlank()) {
                        TopReplyCard(
                            text = topReply,
                            modifier = Modifier.fillMaxWidth().padding(top = 6.dp),
                        )
                    }
                    Column(
                        Modifier.weight(1f).fillMaxWidth(),
                        horizontalAlignment = Alignment.CenterHorizontally,
                        verticalArrangement = Arrangement.Center,
                    ) {
                        Box(Modifier.heightIn(min = 52.dp, max = 124.dp).padding(horizontal = 8.dp), contentAlignment = Alignment.BottomCenter) {
                            if (captions) Bubble(centerCaption, st.ask, busy, compact = false)
                        }
                        Spacer(Modifier.height(14.dp))
                        Visor(
                            mood,
                            level,
                            Modifier.size(width = 256.dp, height = 221.dp),
                            framing = Framing.COMPANION,
                            blindfold = st.blindfold,
                            onTap = if (busy) stop else null,
                        )
                        Spacer(Modifier.height(14.dp))
                        Text(
                            when {
                                !connected -> "Connecting to your PC…"
                                busy -> "Tap Auren to stop"
                                conversation -> "Just talk"
                                else -> "Paused"
                            },
                            color = Live.Muted, fontSize = 13.sp,
                        )
                    }
                }
            }
        }

        Row(
            Modifier.fillMaxWidth().padding(horizontal = 32.dp, vertical = 20.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            RoundButton("Type a message", { typing = true }, size = 56.dp, enabled = connected) {
                Icon(Icons.Filled.Add, null, tint = if (connected) Live.Text else Live.Faint)
            }
            RoundButton(
                if (conversation) "Pause listening" else "Resume listening",
                { if (conversation) Remote.stopConversation() else askMic { Remote.startConversation() } },
                size = 76.dp,
                fill = if (conversation) Live.Raised else Live.Accent,
                enabled = connected || conversation,
            ) {
                if (conversation) PauseGlyph(Live.Text, Modifier.size(26.dp))
                else MicGlyph(Color.White, Modifier.size(28.dp))
            }
            RoundButton("End", exitLive, size = 56.dp, fill = Live.Red.copy(alpha = 0.18f)) {
                Icon(Icons.Filled.Close, null, tint = Live.Red)
            }
        }
    }

    if (typing) {
        val sheet = rememberModalBottomSheetState(skipPartiallyExpanded = true)
        ModalBottomSheet({ typing = false }, sheetState = sheet, containerColor = Live.Surface) {
            TypeMessage { text ->
                Remote.ask(text)
                typing = false
            }
        }
    }
}

@Composable
private fun TopReplyCard(text: String, modifier: Modifier = Modifier) {
    Column(
        modifier
            .widthIn(max = 460.dp)
            .clip(RoundedCornerShape(18.dp))
            .background(Live.Surface)
            .padding(horizontal = 16.dp, vertical = 12.dp),
    ) {
        Caps("Auren", Live.Muted, size = 10)
        Spacer(Modifier.height(4.dp))
        Column(Modifier.heightIn(max = 156.dp).verticalScroll(rememberScrollState())) {
            RichText(text, color = Live.Text)
        }
    }
}

/** A toggle: filled when on. */
@Composable
private fun Toggle(label: String, on: Boolean, onClick: () -> Unit, glyph: @Composable (Color) -> Unit) {
    Box(
        Modifier.size(44.dp).clip(CircleShape).background(if (on) Live.Text else Live.Surface)
            .clickable(role = Role.Switch, onClickLabel = label, onClick = onClick)
            .semantics {
                contentDescription = label
                stateDescription = if (on) "On" else "Off"
            },
        contentAlignment = Alignment.Center,
    ) { glyph(if (on) Live.Bg else Live.Muted) }
}

/** Auren's words over the mascot: what it hears, does, says, asks, or what went wrong. */
@Composable
private fun Bubble(caption: Caption?, ask: String, busy: Boolean, compact: Boolean) {
    AnimatedVisibility(
        caption != null,
        enter = fadeIn() + slideInVertically { it / 4 },
        exit = fadeOut() + slideOutVertically { it / 4 },
    ) {
        val c = caption ?: return@AnimatedVisibility
        Column(
            Modifier.widthIn(max = 420.dp).clip(RoundedCornerShape(22.dp)).background(Live.Surface)
                .animateContentSize().padding(horizontal = 18.dp, vertical = 14.dp),
            horizontalAlignment = if (compact) Alignment.Start else Alignment.CenterHorizontally,
        ) {
            val align = if (compact) TextAlign.Start else TextAlign.Center
            if (c.heard.isNotBlank()) {
                Text("“${c.heard}”", color = Live.Muted, fontSize = 14.sp, fontStyle = FontStyle.Italic,
                    maxLines = 2, overflow = TextOverflow.Ellipsis, textAlign = align)
                Spacer(Modifier.height(6.dp))
            }
            Text(
                c.text,
                color = if (c.kind == CaptionKind.ERROR) Live.Red else Live.Text,
                fontSize = if (compact) 15.sp else 18.sp, lineHeight = if (compact) 21.sp else 25.sp,
                maxLines = if (compact) 3 else 4, overflow = TextOverflow.Ellipsis, textAlign = align,
            )
            if (c.kind == CaptionKind.AWAITING) {
                Row(Modifier.padding(top = 12.dp), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    Pill("Yes", { Remote.answer(true, ask) }, fill = Live.Accent)
                    Pill("No", { Remote.answer(false, ask) }, fill = Live.Press)
                }
            } else if (busy && !compact) {
                Text("Tap to stop", color = Live.Muted, fontSize = 12.sp, modifier = Modifier.padding(top = 8.dp))
            }
        }
    }
}

@Composable
private fun TypeMessage(send: (String) -> Unit) {
    var text by rememberSaveable { mutableStateOf("") }
    val focus = remember { FocusRequester() }
    LaunchedEffect(Unit) { focus.requestFocus() }
    val go = { if (text.isNotBlank()) send(text.trim()) }
    Row(
        Modifier.fillMaxWidth().padding(horizontal = 16.dp).padding(bottom = 16.dp).navigationBarsPadding().imePadding(),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        OutlinedTextField(
            text, { text = it },
            Modifier.weight(1f).focusRequester(focus),
            placeholder = { Text("Message Auren", color = Live.Faint) },
            shape = RoundedCornerShape(24.dp),
            maxLines = 4,
            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Send),
            keyboardActions = KeyboardActions(onSend = { go() }),
            colors = OutlinedTextFieldDefaults.colors(
                focusedTextColor = Live.Text, unfocusedTextColor = Live.Text, cursorColor = Live.Accent,
                focusedBorderColor = Live.Press, unfocusedBorderColor = Live.Raised,
                focusedContainerColor = Live.Bg, unfocusedContainerColor = Live.Bg,
            ),
        )
        Spacer(Modifier.size(10.dp))
        RoundButton("Send", go, size = 48.dp, fill = if (text.isNotBlank()) Live.Accent else Live.Raised,
            enabled = text.isNotBlank()) {
            Icon(Icons.AutoMirrored.Filled.Send, null, tint = Color.White, modifier = Modifier.size(20.dp))
        }
    }
}
