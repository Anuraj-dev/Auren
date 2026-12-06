package app.auren.phone.ui

import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.CubicBezierEasing
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.defaultMinSize
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Shapes
import androidx.compose.material3.SwitchColors
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Shape
import androidx.compose.ui.graphics.drawOutline
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

/**
 * Auren's colours come from the mascot: a cobalt hover-bot with dark visor glass and gold LED eyes;
 * holo cyan while listening, green for healthy/ready, red when something broke.
 *
 * Surfaces are tonal, not outlined: the night sky is the canvas, panels are lit slate glass a step or two
 * brighter, and only a translucent top rim (light from above) separates them. Coloured edges are reserved for
 * what needs attention: a selected option, an approval, an error.
 */
object Au {
    val Night = Color(0xFF070B14)          // base canvas
    val Abyss = Color(0xFF04060C)          // the bottom of the sky
    val Glass = Color(0xFF0F1729)          // base surface: cards, list rows
    val Raised = Color(0xFF152038)         // elevated: user bubbles, active rows
    val Overlay = Color(0xFF1A2742)        // sheets, menus, floating pills
    val Interactive = Color(0xFF213152)    // pressed / interactive fills, tonal buttons
    val Edge = Color(0x14FFFFFF)           // hairline (translucent: never a cage)
    val EdgeBright = Color(0x24FFFFFF)     // top rim / specular
    val Specular = Color(0x17FFFFFF)
    val Cobalt = Color(0xFF4E73B8)
    val CobaltLight = Color(0xFF7097DA)
    val CobaltDark = Color(0xFF2F4B82)
    val Gold = Color(0xFFF5B83D)
    val GoldDeep = Color(0xFFDB951C)
    val Led = Color(0xFFFFD15C)
    val Core = Color(0xFFFFF6D6)
    val Holo = Color(0xFF7FDBFF)
    val Green = Color(0xFF4ADE80)
    val Red = Color(0xFFFF5D5D)
    val Ink = Color(0xFF1D1310)            // dark text on gold
    val Text = Color(0xFFEEF1FA)
    val Dim = Color(0xFFA3AEC9)
    val Muted = Color(0xFF7D8AAD)          // >= 4.5:1 on Night/Glass for captions & timestamps
    val Faint = Color(0xFF4A5470)          // disabled controls & hairlines only
}

object AuMotion {
    const val FAST = 120
    const val MEDIUM = 220
    const val SLOW = 340
    val Ease = CubicBezierEasing(0.2f, 0f, 0f, 1f)
}

val Mono = FontFamily.Monospace

private val AurenTypography = Typography(
    displaySmall = TextStyle(fontSize = 30.sp, lineHeight = 36.sp, fontWeight = FontWeight.SemiBold, letterSpacing = (-0.6).sp, color = Au.Text),
    headlineMedium = TextStyle(fontSize = 24.sp, lineHeight = 30.sp, fontWeight = FontWeight.SemiBold, letterSpacing = (-0.3).sp, color = Au.Text),
    titleLarge = TextStyle(fontSize = 20.sp, lineHeight = 26.sp, fontWeight = FontWeight.SemiBold, letterSpacing = (-0.2).sp, color = Au.Text),
    titleMedium = TextStyle(fontSize = 16.sp, lineHeight = 22.sp, fontWeight = FontWeight.Medium, color = Au.Text),
    bodyLarge = TextStyle(fontSize = 15.sp, lineHeight = 23.sp, color = Au.Text),
    bodyMedium = TextStyle(fontSize = 14.sp, lineHeight = 20.sp, color = Au.Dim),
    bodySmall = TextStyle(fontSize = 12.sp, lineHeight = 17.sp, color = Au.Muted),
    labelMedium = TextStyle(fontFamily = Mono, fontWeight = FontWeight.Bold, fontSize = 11.sp, letterSpacing = 1.4.sp, color = Au.Dim),
)

private val AurenShapes = Shapes(
    extraSmall = RoundedCornerShape(10.dp),
    small = RoundedCornerShape(14.dp),
    medium = RoundedCornerShape(20.dp),
    large = RoundedCornerShape(26.dp),
    extraLarge = RoundedCornerShape(32.dp),
)

@Composable
fun AurenTheme(content: @Composable () -> Unit) {
    val scheme = darkColorScheme(
        primary = Au.Gold, onPrimary = Au.Ink,
        secondary = Au.CobaltLight, onSecondary = Au.Night,
        tertiary = Au.Holo,
        background = Au.Night, onBackground = Au.Text,
        surface = Au.Glass, onSurface = Au.Text,
        surfaceVariant = Au.Raised, onSurfaceVariant = Au.Dim,
        surfaceContainerLowest = Au.Night, surfaceContainerLow = Au.Glass,
        surfaceContainer = Au.Glass, surfaceContainerHigh = Au.Raised, surfaceContainerHighest = Au.Overlay,
        outline = Au.EdgeBright, outlineVariant = Au.Edge,
        error = Au.Red, onError = Au.Night,
    )
    MaterialTheme(colorScheme = scheme, typography = AurenTypography, shapes = AurenShapes, content = content)
}

/**
 * The night sky behind every screen: a deep slate-navy gradient, a cobalt nebula from the top, a mood-tinted
 * aurora (holo while listening, gold while busy, red on errors, almost nothing offline), a low warm horizon and
 * a little static star dust. Static apart from slow colour crossfades, so it costs nothing per frame.
 */
@Composable
fun AuBackground(mood: Mood, modifier: Modifier = Modifier) {
    val tint by animateColorAsState(mood.tint(), tween(900), label = "aura")
    val energy by animateFloatAsState(
        when (mood) { Mood.OFF -> 0.35f; Mood.IDLE -> 0.75f; else -> 1f }, tween(900), label = "energy",
    )
    val stars = remember {
        val rnd = java.util.Random(7)
        List(54) { floatArrayOf(rnd.nextFloat(), rnd.nextFloat() * rnd.nextFloat() * 0.75f, 0.4f + rnd.nextFloat() * 1.1f, 0.05f + rnd.nextFloat() * 0.16f) }
    }
    Canvas(modifier.fillMaxSize()) {
        val w = size.width
        val h = size.height
        drawRect(Brush.verticalGradient(listOf(Color(0xFF0C1530), Au.Night, Au.Abyss), 0f, h))
        drawCircle(
            Brush.radialGradient(listOf(Color(0xFF2E55AE).copy(alpha = 0.42f * energy), Color.Transparent), Offset(w * 0.12f, -h * 0.04f), w * 1.0f),
            w * 1.0f, Offset(w * 0.12f, -h * 0.04f),
        )
        drawCircle(
            Brush.radialGradient(listOf(tint.copy(alpha = 0.20f * energy), Color.Transparent), Offset(w * 0.88f, h * 0.06f), w * 0.85f),
            w * 0.85f, Offset(w * 0.88f, h * 0.06f),
        )
        drawCircle(
            Brush.radialGradient(listOf(Au.Gold.copy(alpha = 0.07f * energy), Color.Transparent), Offset(w * 0.5f, h * 1.1f), w * 0.95f),
            w * 0.95f, Offset(w * 0.5f, h * 1.1f),
        )
        val dp1 = 1.dp.toPx()
        for (s in stars) drawCircle(Color.White.copy(alpha = s[3] * (0.5f + 0.5f * energy)), s[2] * dp1, Offset(s[0] * w, s[1] * h))
    }
}

/** Tonal glass: a top-lit slate fill and a translucent rim that fades down the sides; [accent] lights the rim. */
fun Modifier.auSurface(
    shape: Shape,
    tone: Color = Au.Glass,
    accent: Color = Color.Unspecified,
    accentBottom: Color = Color.Unspecified,
): Modifier = this
    .clip(shape)
    .background(Brush.verticalGradient(listOf(lerp(tone, Color.White, 0.035f), tone)), shape)
    .drawBehind {
        val outline = shape.createOutline(size, layoutDirection, this)
        val stroke = Stroke(1.dp.toPx())
        val brush = if (accent.isSpecified()) {
            Brush.verticalGradient(listOf(accent, if (accentBottom.isSpecified()) accentBottom else accent.copy(alpha = accent.alpha * 0.3f)))
        } else {
            Brush.verticalGradient(0f to Au.Specular, 0.45f to Color.Transparent, 1f to Color.White.copy(alpha = 0.02f))
        }
        drawOutline(outline, brush, style = stroke)
    }

private fun Color.isSpecified() = this != Color.Unspecified
private fun lerp(a: Color, b: Color, t: Float) =
    Color(a.red + (b.red - a.red) * t, a.green + (b.green - a.green) * t, a.blue + (b.blue - a.blue) * t, a.alpha)

/** Tracked uppercase label with safe ellipsis clipping so large font scales never chop words mid-letter. */
@Composable
fun Caps(
    text: String,
    color: Color = Au.Dim,
    modifier: Modifier = Modifier,
    size: Int = 11,
    maxLines: Int = 1,
) {
    Text(
        text.uppercase(),
        modifier = modifier,
        color = color,
        style = TextStyle(
            fontFamily = Mono,
            fontWeight = FontWeight.Bold,
            fontSize = size.sp,
            letterSpacing = (size * 0.14).sp,
        ),
        maxLines = maxLines,
        overflow = TextOverflow.Ellipsis,
    )
}

@Composable
fun Section(text: String, modifier: Modifier = Modifier, trailing: (@Composable () -> Unit)? = null) {
    Row(
        modifier.fillMaxWidth().padding(top = 22.dp, bottom = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Box(Modifier.size(width = 10.dp, height = 2.dp).clip(RoundedCornerShape(1.dp)).background(Au.Gold.copy(alpha = 0.8f)))
        Spacer(Modifier.width(8.dp))
        Caps(text, Au.Dim, Modifier.weight(1f), size = 10)
        trailing?.invoke()
    }
}

/**
 * A tonal glass panel. With the default rim it is lit from above only; pass a coloured [borderTop] (gold for an
 * approval, red for a broken link) to light the whole edge.
 */
@Composable
fun GlassCard(
    modifier: Modifier = Modifier,
    background: Color = Au.Glass,
    borderTop: Color = Color.Unspecified,
    borderBottom: Color = Color.Unspecified,
    shape: Shape = RoundedCornerShape(20.dp),
    padding: PaddingValues = PaddingValues(16.dp),
    content: @Composable ColumnScope.() -> Unit,
) {
    val accent = if (borderTop == Au.EdgeBright || borderTop == Au.Edge) Color.Unspecified else borderTop
    Column(
        modifier
            .fillMaxWidth()
            .auSurface(shape, background, accent, if (accent.isSpecified()) borderBottom else Color.Unspecified)
            .padding(padding),
        content = content,
    )
}

/** A softly tinted circular well holding an icon: how cards and rows show what they are. */
@Composable
fun IconWell(
    icon: ImageVector,
    tint: Color,
    modifier: Modifier = Modifier,
    size: Dp = 36.dp,
    enabled: Boolean = true,
) {
    val c = if (enabled) tint else Au.Faint
    Box(
        modifier
            .size(size)
            .clip(RoundedCornerShape(size * 0.36f))
            .background(Brush.linearGradient(listOf(c.copy(alpha = 0.26f), c.copy(alpha = 0.08f))))
            .drawBehind {
                drawRoundRect(
                    Brush.verticalGradient(listOf(c.copy(alpha = 0.45f), Color.Transparent)),
                    cornerRadius = androidx.compose.ui.geometry.CornerRadius(this.size.minDimension * 0.36f),
                    style = Stroke(1.dp.toPx()),
                )
            },
        contentAlignment = Alignment.Center,
    ) {
        Icon(icon, null, tint = c, modifier = Modifier.size(size * 0.5f))
    }
}

/** A glowing status dot: a soft halo around a solid core. */
@Composable
fun GlowDot(color: Color, modifier: Modifier = Modifier, size: Dp = 8.dp) {
    Canvas(modifier.size(size)) {
        val r = this.size.minDimension / 2
        drawCircle(Brush.radialGradient(listOf(color.copy(alpha = 0.55f), Color.Transparent), center, r), r)
        drawCircle(color, r * 0.55f)
    }
}

@Composable
fun StatusPill(
    label: String,
    dotColor: Color,
    modifier: Modifier = Modifier,
    textColor: Color = Au.Text,
    fill: Color = Color.Unspecified,
    border: Color = Color.Unspecified,
) {
    val bg = if (fill.isSpecified() && fill != Au.Glass) fill else dotColor.copy(alpha = 0.12f)
    Row(
        modifier
            .clip(RoundedCornerShape(50))
            .background(Brush.verticalGradient(listOf(bg.copy(alpha = bg.alpha * 1.3f), bg)))
            .drawBehind {
                val edge = if (border.isSpecified() && border != Au.Edge) border else dotColor.copy(alpha = 0.22f)
                drawRoundRect(
                    Brush.verticalGradient(listOf(edge, edge.copy(alpha = edge.alpha * 0.25f))),
                    cornerRadius = androidx.compose.ui.geometry.CornerRadius(size.height / 2),
                    style = Stroke(1.dp.toPx()),
                )
            }
            .padding(start = 8.dp, end = 11.dp, top = 5.dp, bottom = 5.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        GlowDot(dotColor, size = 12.dp)
        Spacer(Modifier.width(5.dp))
        Caps(label, textColor, size = 10, maxLines = 1)
    }
}

/** The one loud button: a lit gold bar with a highlight along its top. */
@Composable
fun GoldButton(
    label: String,
    modifier: Modifier = Modifier,
    enabled: Boolean = true,
    minHeight: Dp = 46.dp,
    onClick: () -> Unit,
) {
    val shape = RoundedCornerShape(50)
    Button(
        onClick = onClick,
        enabled = enabled,
        modifier = modifier
            .defaultMinSize(minHeight = minHeight)
            .clip(shape)
            .background(
                if (enabled) Brush.verticalGradient(listOf(Au.Led, Au.Gold, Au.GoldDeep))
                else Brush.verticalGradient(listOf(Au.Raised, Au.Raised)),
            )
            .drawBehind {
                if (enabled) drawRoundRect(
                    Brush.verticalGradient(listOf(Color.White.copy(alpha = 0.55f), Color.Transparent), 0f, size.height * 0.5f),
                    cornerRadius = androidx.compose.ui.geometry.CornerRadius(size.height / 2),
                    style = Stroke(1.dp.toPx()),
                )
            },
        shape = shape,
        colors = ButtonDefaults.buttonColors(
            containerColor = Color.Transparent,
            contentColor = Au.Ink,
            disabledContainerColor = Color.Transparent,
            disabledContentColor = Au.Faint,
        ),
        contentPadding = PaddingValues(horizontal = 20.dp, vertical = 10.dp),
    ) {
        Text(label, color = if (enabled) Au.Ink else Au.Faint, fontWeight = FontWeight.SemiBold, maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}

/** A tonal secondary button: lit slate, no cage. A non-default [borderColor] marks it (e.g. red for destructive). */
@Composable
fun QuietButton(
    label: String,
    modifier: Modifier = Modifier,
    enabled: Boolean = true,
    tint: Color = Au.Text,
    borderColor: Color = Au.EdgeBright,
    minHeight: Dp = 46.dp,
    onClick: () -> Unit,
) {
    OutlinedButton(
        onClick = onClick,
        modifier = modifier.defaultMinSize(minHeight = minHeight),
        enabled = enabled,
        shape = RoundedCornerShape(50),
        border = BorderStroke(
            1.dp,
            if (!enabled) Au.Edge else if (borderColor == Au.EdgeBright) Au.Specular else borderColor.copy(alpha = 0.6f),
        ),
        colors = ButtonDefaults.outlinedButtonColors(
            containerColor = if (borderColor == Au.EdgeBright) Au.Interactive.copy(alpha = 0.75f) else borderColor.copy(alpha = 0.1f),
            disabledContainerColor = Au.Glass.copy(alpha = 0.6f),
        ),
        contentPadding = PaddingValues(horizontal = 18.dp, vertical = 10.dp),
    ) {
        Text(label, color = if (enabled) tint else Au.Faint, fontWeight = FontWeight.Medium, maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}

/** Switches: a gold track with a warm-white thumb when on, a recessed slate track when off. */
@Composable
fun auSwitchColors(): SwitchColors = SwitchDefaults.colors(
    checkedThumbColor = Au.Core,
    checkedTrackColor = Au.Gold,
    checkedBorderColor = Color.Transparent,
    uncheckedThumbColor = Au.Dim,
    uncheckedTrackColor = Au.Night,
    uncheckedBorderColor = Au.EdgeBright,
    disabledCheckedTrackColor = Au.Gold.copy(alpha = 0.3f),
    disabledUncheckedTrackColor = Au.Glass,
)

/** A full-bleed sky for screens that need one outside the main scaffold (share sheet). */
@Composable
fun AuSky(mood: Mood = Mood.IDLE, content: @Composable () -> Unit) {
    Box(Modifier.fillMaxSize()) {
        AuBackground(mood)
        content()
    }
}
