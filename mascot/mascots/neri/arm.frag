#version 440
layout(location = 0) in vec2 uv;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
  mat4 qt_Matrix;
  float qt_Opacity;
  vec4 ab;
  vec4 cd;
  float thick;
  float from;
  float glow;
  float shade;
  float grey;
  float wave;     // units, how much it ripples
  float phase;
  float lod;      // the picture's level of detail: known, and in a tight bend the GPU guesses wrong
  float u;
};
layout(binding = 1) uniform sampler2D source;
void main() {
  vec4 c = textureLod(source, uv, lod);
  float tip = smoothstep(0.68, 1.0, uv.y);
  c.rgb = mix(c.rgb, c.a * vec3(0.52, 0.42, 0.62), 0.22 * (1.0 - tip));          // a little warmer, as painted
  c.rgb *= mix(1.0 - shade, 1.0, tip * 0.7) * mix(0.62, 1.0, smoothstep(0.0, 0.35, uv.y));
  c.rgb += c.a * vec3(1.0, 0.74, 0.36) * tip * glow * 0.45;
  c.rgb = mix(c.rgb, vec3(dot(c.rgb, vec3(0.3, 0.59, 0.11))), grey);
  c *= smoothstep(from - 0.10, from + 0.06, uv.y + step(from, 0.0));
  fragColor = min(c, vec4(c.a)) * qt_Opacity;
}
