package app.auren.phone.ui

import android.content.ClipData
import android.content.ClipboardManager
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.border
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.LinkAnnotation
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.TextLinkStyles
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.auren.phone.Remote

private sealed interface Block {
    data class Paragraph(val text: String) : Block
    data class Code(val lang: String, val code: String) : Block
    data class Bullet(val marker: String, val text: String) : Block
}

/** Lightweight, safe Markdown renderer for Auren replies: bold, italic, inline code, fenced code blocks, bullets, and links. */
@Composable
fun RichText(
    text: String,
    modifier: Modifier = Modifier,
    color: Color = Au.Text,
) {
    val blocks = remember(text) { parseBlocks(text) }
    Column(modifier, verticalArrangement = Arrangement.spacedBy(8.dp)) {
        blocks.forEach { block ->
            when (block) {
                is Block.Code -> CodeCard(block.lang, block.code)
                is Block.Bullet -> Row(Modifier.fillMaxWidth()) {
                    Text(
                        block.marker,
                        color = Au.Gold,
                        fontSize = 15.sp,
                        lineHeight = 22.sp,
                        modifier = Modifier.padding(end = 8.dp),
                    )
                    Text(
                        remember(block.text, color) { inlineAnnotated(block.text, color) },
                        fontSize = 15.sp,
                        lineHeight = 22.sp,
                        modifier = Modifier.weight(1f),
                    )
                }
                is Block.Paragraph -> Text(
                    remember(block.text, color) { inlineAnnotated(block.text, color) },
                    fontSize = 15.sp,
                    lineHeight = 22.sp,
                )
            }
        }
    }
}

@Composable
private fun CodeCard(lang: String, code: String) {
    val ctx = LocalContext.current
    Column(
        Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(16.dp))
            .background(Au.Abyss.copy(alpha = 0.75f)),
    ) {
        Row(
            Modifier
                .fillMaxWidth()
                .background(Au.Interactive.copy(alpha = 0.5f))
                .padding(start = 12.dp, end = 4.dp, top = 4.dp, bottom = 4.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Box(Modifier.weight(1f)) {
                Caps(
                    lang.ifBlank { "code" },
                    Au.Gold,
                    Modifier
                        .clip(RoundedCornerShape(50))
                        .background(Au.Gold.copy(alpha = 0.12f))
                        .padding(horizontal = 8.dp, vertical = 3.dp),
                    size = 9,
                )
            }
            IconButton(
                onClick = {
                    ctx.getSystemService(ClipboardManager::class.java)
                        ?.setPrimaryClip(ClipData.newPlainText("Auren code", code))
                    Remote.say("Copied code")
                },
                modifier = Modifier.size(32.dp),
            ) {
                Icon(AuIcons.Copy, "Copy code", tint = Au.Dim, modifier = Modifier.size(15.dp))
            }
        }
        Text(
            code,
            color = Au.Text,
            fontFamily = FontFamily.Monospace,
            fontSize = 12.5.sp,
            lineHeight = 18.sp,
            modifier = Modifier
                .fillMaxWidth()
                .horizontalScroll(rememberScrollState())
                .padding(12.dp),
        )
    }
}

private fun parseBlocks(raw: String): List<Block> {
    val lines = raw.replace("\r\n", "\n").split('\n')
    val out = ArrayList<Block>()
    val para = StringBuilder()
    var i = 0

    fun flushPara() {
        val t = para.toString().trimEnd()
        if (t.isNotEmpty()) out.add(Block.Paragraph(t))
        para.clear()
    }

    while (i < lines.size) {
        val line = lines[i]
        val trimmed = line.trimStart()
        if (trimmed.startsWith("```")) {
            flushPara()
            val lang = trimmed.removePrefix("```").trim()
            val code = StringBuilder()
            i++
            while (i < lines.size && !lines[i].trimStart().startsWith("```")) {
                if (code.isNotEmpty()) code.append('\n')
                code.append(lines[i])
                i++
            }
            out.add(Block.Code(lang, code.toString()))
            i++
            continue
        }
        val bullet = Regex("""^\s*([-*•]|\d+\.)\s+(.+)$""").matchEntire(line)
        if (bullet != null) {
            flushPara()
            val marker = bullet.groupValues[1].let { if (it in setOf("-", "*", "•")) "•" else it }
            out.add(Block.Bullet(marker, bullet.groupValues[2]))
            i++
            continue
        }
        if (line.isBlank()) {
            flushPara()
        } else {
            if (para.isNotEmpty()) para.append('\n')
            para.append(line)
        }
        i++
    }
    flushPara()
    return if (out.isEmpty()) listOf(Block.Paragraph(raw)) else out
}

private val INLINE_TOKEN = Regex(
    """(`[^`\n]+`|\*\*[^*\n]+\*\*|\*[^*\n]+\*|\[([^\]\n]+)\]\((https?://[^)\s]+)\)|https?://[^\s<>()]+)"""
)

private fun inlineAnnotated(text: String, baseColor: Color): AnnotatedString = buildAnnotatedString {
    withStyle(SpanStyle(color = baseColor)) {
        var cursor = 0
        for (m in INLINE_TOKEN.findAll(text)) {
            if (m.range.first > cursor) append(text.substring(cursor, m.range.first))
            val tok = m.value
            when {
                tok.startsWith("`") && tok.endsWith("`") && tok.length >= 2 -> {
                    withStyle(SpanStyle(fontFamily = FontFamily.Monospace, background = Au.Raised, color = Au.Core)) {
                        append(" ${tok.substring(1, tok.length - 1)} ")
                    }
                }
                tok.startsWith("**") && tok.endsWith("**") && tok.length >= 4 -> {
                    withStyle(SpanStyle(fontWeight = FontWeight.SemiBold, color = Au.Text)) {
                        append(tok.substring(2, tok.length - 2))
                    }
                }
                tok.startsWith("*") && tok.endsWith("*") && tok.length >= 2 -> {
                    withStyle(SpanStyle(fontStyle = FontStyle.Italic)) {
                        append(tok.substring(1, tok.length - 1))
                    }
                }
                tok.startsWith("[") -> {
                    val label = m.groupValues[2]
                    val url = m.groupValues[3]
                    pushLink(
                        LinkAnnotation.Url(
                            url,
                            TextLinkStyles(SpanStyle(color = Au.Holo, textDecoration = TextDecoration.Underline)),
                        )
                    )
                    append(label)
                    pop()
                }
                else -> {
                    val url = tok.trimEnd('.', ',', ';', '!', '?')
                    val trail = tok.substring(url.length)
                    pushLink(
                        LinkAnnotation.Url(
                            url,
                            TextLinkStyles(SpanStyle(color = Au.Holo, textDecoration = TextDecoration.Underline)),
                        )
                    )
                    append(url)
                    pop()
                    if (trail.isNotEmpty()) append(trail)
                }
            }
            cursor = m.range.last + 1
        }
        if (cursor < text.length) append(text.substring(cursor))
    }
}
