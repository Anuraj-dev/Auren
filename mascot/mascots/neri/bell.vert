#version 440
// Neri's bell (front and inside wall share it, so they always move together). The hem flares and
// pinches like a swimming jellyfish, trails behind her when she moves, ripples, and lifts at a side.
layout(location = 0) in vec4 qt_Vertex;
layout(location = 1) in vec2 qt_MultiTexCoord0;
layout(location = 0) out vec2 uv;
layout(std140, binding = 0) uniform buf {
  mat4 qt_Matrix;
  float qt_Opacity;
  float phase;
  float flare;    // -1 pinched .. 1 wide open
  float dragX;    // units the hem trails sideways
  float dragY;    // units the hem trails up or down
  float turn;     // the head's turn, -1..1
  float liftL;    // units the hem is lifted at the left, right
  float liftR;
  float ripple;   // units
  float depth;    // 1 front, -1 inside wall
  float glow;
  float wave;     // the voice travelling through the light, 0..1
  float rim;      // a glint running along the rim, 0..1 (below 0: none)
  float grey;
  vec2 size;      // the picture, in units
  float u;
  vec2 grab;      // where she is held, in units from the top middle of the picture
  vec2 pull;      // units the jelly there is pulled out
};
void main() {
  uv = qt_MultiTexCoord0;
  float x = uv.x * 2.0 - 1.0, y = uv.y;
  float k = pow(y, 1.7);
  vec2 p = vec2(x * size.x * 0.5, y * size.y);
  p.x *= 1.0 + flare * 0.24 * k - 0.03 * flare;
  p.y *= 1.0 - flare * 0.085;
  p.x += dragX * k * k;
  p.y += dragY * k * (0.35 + 0.65 * x * x);
  p.x += turn * depth * 0.75 * (1.0 - x * x) * k;
  p.y -= liftL * k * smoothstep(-0.1, -1.0, x) + liftR * k * smoothstep(0.1, 1.0, x);
  p.y += ripple * k * k * sin(x * 7.0 + phase);
  p.x += ripple * 0.5 * k * k * cos(x * 5.0 + phase * 0.8);
  vec2 far = p - grab;
  p += pull * exp(-dot(far, far) / 11.5);
  gl_Position = qt_Matrix * vec4((p + vec2(size.x * 0.5, 0.0)) * u, 0.0, 1.0);
}
