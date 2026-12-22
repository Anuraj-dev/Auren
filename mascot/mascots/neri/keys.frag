#version 440
// Her keyboard of light, seen from above: the flat picture laid down in perspective, its keys standing up
// from it. A struck key goes down and lights; the light runs on over the keys around it.
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
  mat4 qt_Matrix;
  float qt_Opacity;
  vec2 size;      // of this item, units
  vec4 board;     // its back edge: the middle's x and y; how wide it is there; how wide at the front
  float deep;     // from the back edge to the front one, units
  float px;
  float lod;
  float glow;
  vec4 k0;        // the last strokes: column, row, age in seconds, how hard
  vec4 k1;
  vec4 k2;
  vec4 k3;
  vec4 k4;
  vec4 k5;
  vec4 k6;
  vec4 k7;
};
layout(binding = 1) uniform sampler2D source;

const vec2 FLAT = vec2(10.6, 4.64);                    // the board lying flat, units
const vec2 FIRST = vec2(0.101, 0.200), STEP = vec2(0.1144, 0.285);     // the keys on the picture
const vec3 GOLD = vec3(1.0, 0.70, 0.24);

vec2 lay(vec2 p) {         // a spot on the screen to one on the board, 0..1
  float w = max(1.0, board.z + (board.w - board.z) * p.y / deep);
  return vec2(p.x / w + 0.5, (1.0 / w - 1.0 / board.z) / (1.0 / board.w - 1.0 / board.z));
}
float box(vec2 p, vec2 b, float r) { p = abs(p) - b + r; return length(max(p, 0.0)) + min(max(p.x, p.y), 0.0) - r; }
float cover(float d) { return clamp(0.5 - d / px, 0.0, 1.0); }

void add(vec4 k, vec2 cell, vec2 at, inout float down, inout float heat, inout float spill) {
  if (k.z > 0.9) return;
  vec2 d = (cell - k.xy) * vec2(1.0, 1.1);
  float same = step(dot(d, d), 0.1), far = length(d), ring = far - k.z * 15.0;
  down = max(down, same * smoothstep(0.0, 0.012, k.z) * (1.0 - smoothstep(0.045, 0.125, k.z)));
  heat += same * 1.25 * exp(-k.z * (k.w > 1.2 ? 5.5 : 10.0)) + (1.0 - same) * min(k.w, 1.5) * 0.62 * exp(-ring * ring * 0.9 - k.z * (k.w > 1.2 ? 2.6 : 5.5));
  vec2 s = at - k.xy;
  spill += k.w * exp(-dot(s, s) * 0.55 - k.z * 6.0);
}
void heatAt(vec2 cell, vec2 at, out float down, out float heat, out float spill) {
  down = 0.0; heat = 0.0; spill = 0.0;
  add(k0, cell, at, down, heat, spill); add(k1, cell, at, down, heat, spill);
  add(k2, cell, at, down, heat, spill); add(k3, cell, at, down, heat, spill);
  add(k4, cell, at, down, heat, spill); add(k5, cell, at, down, heat, spill);
  add(k6, cell, at, down, heat, spill); add(k7, cell, at, down, heat, spill);
}
void over(inout vec4 c, vec3 rgb, float a) { c = vec4(rgb * a, a) + c * (1.0 - a); }

void main() {
  vec2 p = qt_TexCoord0 * size - board.xy;
  vec4 c = vec4(0.0);
  // the light it floats on
  vec2 g = vec2(p.x / (board.w * 0.5), (p.y - deep - 0.35) / 1.1);
  c = vec4(GOLD, 0.0) * 0.30 * glow * exp(-dot(g, g) * 2.2);
  c.a = c.r * 0.7;
  // its front edge, then the top
  float slab = box((lay(p - vec2(0.0, 0.42)) - 0.5) * FLAT, FLAT * 0.5, 0.5);
  over(c, mix(vec3(0.44, 0.32, 0.62), vec3(0.98, 0.72, 0.42), smoothstep(-0.16, -0.02, slab)), cover(slab));
  vec2 f = lay(p), b = f * FLAT;
  float top = box(b - FLAT * 0.5, FLAT * 0.5, 0.5);
  if (top < 0.6) {
    vec4 pic = textureLod(source, clamp(f, 0.004, 0.996), lod);
    vec2 at = (f - FIRST) / STEP;
    vec2 cell = vec2(clamp(floor(at.x + 0.5), 0.0, 7.0), clamp(floor(at.y + 0.5), 0.0, 2.0));
    float down, heat, spill;
    heatAt(cell, at, down, heat, spill);
    vec3 deck = mix(pic.rgb / max(pic.a, 0.01), vec3(0.60, 0.47, 0.71), 0.45);
    deck = mix(deck, vec3(1.0, 0.80, 0.42), min(0.85, spill * 0.75 + heat * 0.25));
    over(c, deck, cover(top));
    for (int i = 0; i < 2; i++) {                       // this key, then the one in front, which may stand before it
      vec2 id = cell + vec2(0.0, float(i));
      if (id.y > 2.5) break;
      if (i == 1) heatAt(id, at, down, heat, spill);
      vec2 q = b - (FIRST + STEP * id) * FLAT, half_ = vec2(0.555, 0.565);
      float lift = mix(0.27, 0.03, down);
      float wall = box(vec2(q.x, q.y - clamp(q.y, -lift, 0.0)), half_, 0.2);
      wall = min(wall, box(q + vec2(0.0, lift * 0.5), half_ + vec2(0.0, lift * 0.5), 0.2));
      over(c, mix(vec3(0.80, 0.55, 0.60), vec3(1.0, 0.66, 0.24), min(1.0, heat)), cover(wall));
      float cap = box(q + vec2(0.0, lift), half_, 0.2);
      vec3 paint = textureLod(source, clamp(f + vec2(0.0, lift / FLAT.y), 0.01, 0.99), lod).rgb;
      paint *= mix(vec3(0.95, 0.90, 0.99), vec3(1.0), min(1.0, heat));          // cool until lit
      paint = mix(paint, vec3(1.0, 0.76, 0.32), min(0.92, heat * 0.85));
      paint += vec3(1.0, 0.92, 0.7) * max(0.0, heat - 0.75) * 0.7 * (1.0 - smoothstep(0.0, 0.75, length(q + vec2(0.0, lift))));
      over(c, min(paint, 1.0), cover(cap));
    }
  }
  fragColor = min(c, vec4(1.0)) * qt_Opacity;
}
