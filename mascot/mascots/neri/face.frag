#version 440
// Neri's face, drawn live on the blank painted head: it turns, looks, blinks, smiles, worries, talks.
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
  mat4 qt_Matrix;
  float qt_Opacity;
  vec2 size;      // units
  vec2 turn;      // the head, -1..1
  vec2 look;      // the eyes, -1..1
  vec2 open;      // left, right eyelid, 0..1
  float wide;     // bigger eyes, 0..1
  float happy;    // ^ ^
  float sad;      // slanted lids, worried brows
  float mouth;    // open, 0..1
  float mouthW;   // round 0 .. wide 1
  float smile;    // -1..1
  float blush;
  float glow;     // the bell's light on her forehead
  float grey;
  float px;       // one pixel, in units
};
layout(binding = 1) uniform sampler2D source;

const vec3 INK = vec3(0.15, 0.085, 0.10);
float fill(float d) { return smoothstep(px, -px, d); }

void eye(inout vec3 col, vec2 q, float s, float o) {
  float near = 1.0 - 0.17 * turn.x * s;                 // the far eye gets narrower
  vec2 c = vec2(s * 1.78 * (1.0 - 0.07 * turn.x * s) + turn.x * 1.0, 0.42 + turn.y * 0.62);
  vec2 r = vec2(0.98 * near, 1.08) * (1.0 + 0.1 * wide);
  vec2 e = (q - c) / r;
  e.x -= 0.05 * s * e.y;
  float bow = 1.0 - e.x * e.x, inx = fill((abs(e.x) - 1.0) * r.x);
  float arc = sqrt(max(bow, 0.0));
  float shut = mix(0.22 + 0.34 * bow, 0.34 - 0.72 * bow, happy);       // a closed eye: a soft U, or ^
  float k = 1.0 - o * (1.0 - happy);
  float top = mix(-arc, shut, k);
  top = max(top, mix(-1.2, -0.42 + 0.42 * e.x * s, sad) * (1.0 - k) + shut * k);
  float low = mix(arc, shut, smoothstep(0.35, 1.0, k));

  // the socket's soft shade, then the white
  float in0 = inx * fill((top - e.y) * r.y) * fill((e.y - low) * r.y);
  vec3 w = mix(vec3(0.99, 0.965, 0.93), vec3(0.80, 0.72, 0.74), smoothstep(0.5, -0.75, e.y - max(top + 0.55, -0.45)) * 0.75);
  // iris: near black at the top to bright gold at the bottom, like the painting
  vec2 i = (e - look * vec2(0.30, 0.33) - vec2(0.0, 0.03)) / vec2(0.70 / near * near, 0.72);
  float ir = length(i);
  vec3 iris = mix(vec3(0.20, 0.10, 0.03), vec3(0.98, 0.72, 0.18), smoothstep(-0.35, 0.95, i.y));
  iris += vec3(0.35, 0.24, 0.05) * smoothstep(0.35, 0.0, length(i - vec2(0.0, 0.62)));
  iris = mix(iris, INK * 0.35, smoothstep(0.62, 0.50, ir));                       // pupil
  iris = mix(iris, INK * 0.8, smoothstep(0.84, 1.0, ir));                         // its dark ring
  w = mix(w, iris, fill((ir - 1.0) * 0.68));
  w = mix(w, vec3(1.0), fill((length((i - vec2(-0.26, -0.40)) / vec2(1.0, 1.15)) - 0.215) * 0.68));
  w = mix(w, vec3(1.0, 0.93, 0.8), 0.75 * fill((length(i - vec2(0.30, 0.36)) - 0.10) * 0.68));
  col = mix(col, w, in0);

  // the lash line follows the lid; a thinner line closes the eye below
  float lash = mix(0.105, 0.085, k) * (0.45 + 0.75 * bow);
  float slope = 1.0 + 1.1 * (1.0 - k) * e.x * e.x;
  col = mix(col, INK, inx * fill(abs(e.y - top) * r.y / slope - lash));
  float ring = abs(length(e) - 1.0) * min(r.x, r.y);
  col = mix(col, INK, (1.0 - k) * (1.0 - k) * fill(ring - mix(0.022, 0.075, smoothstep(0.3, -0.5, e.y))) * step(top - 0.02, e.y));

  // a worried brow
  vec2 b = q - c - vec2(-0.1 * s, -1.42);
  float by = b.y - 0.30 * b.x * s - 0.16 * b.x * b.x;
  col = mix(col, mix(col, INK, 0.7), clamp(sad * 1.3 - 0.3, 0.0, 1.0) * fill(abs(by) - 0.055 * (1.0 - b.x * b.x / 0.4)) * step(abs(b.x), 0.62));
}

void main() {
  vec4 t = texture(source, qt_TexCoord0);
  vec2 q = (qt_TexCoord0 - 0.5) * size;
  vec3 col = t.rgb / max(t.a, 0.004);
  col *= mix(vec3(0.66, 0.54, 0.70), vec3(1.0), smoothstep(-2.6, -0.3, q.y));       // the bell's shadow
  col += vec3(0.30, 0.17, 0.04) * glow * smoothstep(1.2, -2.4, q.y);
  for (float s = -1.0; s < 2.0; s += 2.0)
    col = mix(col, vec3(0.98, 0.50, 0.46), blush * 0.5 * exp(-2.2 * dot((q - vec2(s * 2.65 + turn.x * 0.8, 1.45 + turn.y * 0.5)) * vec2(1.0, 1.7),
                                                                   (q - vec2(s * 2.65 + turn.x * 0.8, 1.45 + turn.y * 0.5)) * vec2(1.0, 1.7))));
  eye(col, q, -1.0, open.x);
  eye(col, q, 1.0, open.y);

  // mouth
  vec2 m = q - vec2(turn.x * 1.12, 1.62 + turn.y * 0.66);
  float w = mix(0.24, 0.62, mouthW) * mix(1.0, 1.12, mouth);
  float x = m.x / w, bow = 1.0 - x * x;
  float line = abs(m.y - smile * 0.22 * (bow - 0.5)) - 0.048 * (0.35 + 0.65 * bow);
  float gap = smoothstep(0.03, 0.12, mouth);
  col = mix(col, INK * 1.6, (1.0 - gap) * fill(max(line, (abs(x) - 1.0) * w)));
  float up = -mix(0.35, 0.10, mouthW) * mouth * sqrt(max(bow, 0.0)) + 0.05 * bow;
  float dn = (0.20 + 0.85 * mouth) * sqrt(max(bow, 0.0));
  float inm = fill((abs(x) - 1.0) * w) * fill(up - m.y) * fill(m.y - dn);
  vec3 mc = mix(vec3(0.34, 0.11, 0.11), vec3(0.86, 0.42, 0.36), fill(length((m - vec2(0.0, 0.30 + 0.72 * mouth)) / vec2(w * 0.85, 0.42 + 0.1 * mouth)) * 0.5 - 0.5));
  col = mix(col, mc, gap * inm);

  col = mix(col, vec3(dot(col, vec3(0.3, 0.59, 0.11))) * 0.9, grey);
  fragColor = vec4(clamp(col, 0.0, 1.0) * t.a, t.a) * qt_Opacity;
}
