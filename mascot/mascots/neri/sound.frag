#version 440
// Listening: arcs of sound arriving at her ear (the middle of the left edge).
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
  mat4 qt_Matrix;
  float qt_Opacity;
  float phase;
  float level;
  float px;
};
void main() {
  vec2 q = vec2(qt_TexCoord0.x, (qt_TexCoord0.y - 0.5) * 1.6);
  float r = length(q), a = abs(atan(q.y, q.x));
  float n = r * 3.6 + phase;
  float w = abs(fract(n) - 0.5) / 3.6;
  float line = smoothstep(px, -px, w - 0.016 - 0.030 * level * (1.0 - r));
  float fade = smoothstep(1.0, 0.72, r) * smoothstep(0.10, 0.26, r) * smoothstep(0.62, 0.40, a);
  float k = line * fade * (0.18 + 0.82 * level);
  fragColor = vec4(1.0, 0.80, 0.42, 1.0) * k * qt_Opacity;
}
