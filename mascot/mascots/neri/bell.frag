#version 440
layout(location = 0) in vec2 uv;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
  mat4 qt_Matrix;
  float qt_Opacity;
  float phase;
  float flare;
  float dragX;
  float dragY;
  float turn;
  float liftL;
  float liftR;
  float ripple;
  float depth;
  float glow;
  float wave;
  float rim;
  float grey;
  vec2 size;
  float u;
  vec2 grab;
  vec2 pull;
};
layout(binding = 1) uniform sampler2D source;
void main() {
  vec4 c = texture(source, uv);
  float gold = smoothstep(0.02, 0.5, c.r - c.b);
  float d = length((uv - vec2(0.5, 0.56)) * vec2(1.35, 1.0));       // from the heart of the light
  float ring = pow(0.5 + 0.5 * sin(d * 26.0 - phase * 5.0), 3.0) * smoothstep(0.62, 0.1, d);
  c.rgb += c.rgb * gold * (glow * 0.6 - 0.14);
  c.rgb += c.a * vec3(1.0, 0.72, 0.34) * (wave * ring * 0.26 + glow * 0.14 * smoothstep(0.45, 0.0, d)) * max(depth, 0.35);
  float glint = smoothstep(0.09, 0.0, abs(uv.x - rim)) * step(0.0, rim) * gold * smoothstep(0.5, 0.6, uv.y);
  c.rgb += c.a * vec3(1.0, 0.86, 0.6) * glint * 0.8;
  c.rgb = mix(c.rgb, vec3(dot(c.rgb, vec3(0.3, 0.59, 0.11))), grey);
  fragColor = min(c, vec4(c.a)) * qt_Opacity;
}
