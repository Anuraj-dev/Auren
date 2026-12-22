#version 440
// One tentacle: a straight picture bent along a curve (a cubic through a, b, c, d; units).
layout(location = 0) in vec4 qt_Vertex;
layout(location = 1) in vec2 qt_MultiTexCoord0;
layout(location = 0) out vec2 uv;
layout(std140, binding = 0) uniform buf {
  mat4 qt_Matrix;
  float qt_Opacity;
  vec4 ab;
  vec4 cd;
  float thick;    // units
  float from;     // only the part beyond this share of its length is drawn (a hand in front of her)
  float glow;
  float shade;
  float grey;
  float wave;     // units, how much it ripples
  float phase;
  float lod;      // the picture's level of detail: known, and in a tight bend the GPU guesses wrong
  float u;
};
void main() {
  uv = qt_MultiTexCoord0;
  float t = uv.y, s = 1.0 - t;
  vec2 p = s * s * s * ab.xy + 3.0 * s * s * t * ab.zw + 3.0 * s * t * t * cd.xy + t * t * t * cd.zw;
  vec2 g = s * s * (ab.zw - ab.xy) + 2.0 * s * t * (cd.xy - ab.zw) + t * t * (cd.zw - cd.xy);
  vec2 h = s * (cd.xy - 2.0 * ab.zw + ab.xy) + t * (cd.zw - 2.0 * cd.xy + ab.zw);
  float len = max(length(g), 1e-3);
  vec2 n = vec2(g.y, -g.x) / len;
  // on the inside of a tight bend the edge would fold over itself: hold it at the bend's centre
  float bend = (g.x * h.y - g.y * h.x) * 2.0 / (3.0 * len * len * len);
  float off = (uv.x - 0.5) * thick * mix(1.15, 1.0, t);
  if (off * bend < 0.0) off = sign(off) * min(abs(off), 0.7 / abs(bend));
  p += n * (off + wave * t * sin(t * 5.5 - phase));
  gl_Position = qt_Matrix * vec4(p * u, 0.0, 1.0);
}
