import QtQuick
import "motion.js" as Motion

// Moves the mascot when nobody holds it: thrown, it keeps its speed, slows down and bounces off the edges of
// the screens, then drifts to `home`, the nearest place where all of it fits, and rests.
// px/py is the middle of its body, in px in the layout of all screens together.
Item {
  id: flight

  property var screens: []
  property real halfW: 48            // from the middle of the body to its side: where it touches an edge
  property real halfH: 39
  property rect room: Qt.rect(72, 75, 144, 114)    // the whole mascot around that middle (x and y: left of and above it)
  property bool held: false          // the pointer has it

  property real px: 0
  property real py: 0
  property real vx: 0
  property real vy: 0
  property point home: Qt.point(0, 0)
  property bool flung: false
  property bool resting: true

  // px a second. Moving it somewhere, people let go while the hand still brakes: only a fast release is a throw.
  readonly property real throwSpeed: 1000
  readonly property real slow: 45    // a throw slower than this is over
  readonly property real fastest: 3800

  signal moved(real x, real y)
  signal bumped(real speed)          // it hit an edge
  signal settled()                   // it is home and still

  /// The nearest place on a screen where all of the mascot fits.
  function restAt(x, y, screen) {
    const s = screen || Motion.screenAt(screens, x, y)
    if (!s) return Qt.point(x, y)
    return Qt.point(Motion.within(s.x + room.x, s.x + s.width - (room.width - room.x), x),
                    Motion.within(s.y + room.y, s.y + s.height - (room.height - room.y), y))
  }
  /// Let go at this place with this speed. Put down gently, it stays on `screen`.
  function release(x, y, speedX, speedY, screen) {
    px = x; py = y
    flung = Math.hypot(speedX, speedY) >= throwSpeed
    vx = flung ? speedX : 0; vy = flung ? speedY : 0
    home = restAt(x, y, flung ? null : screen)
    resting = false
  }
  /// The pointer has it. True when that stopped a throw.
  function grab() {
    const flew = flung
    if (flew) { flung = false; home = restAt(px, py) }
    vx = vy = 0
    return flew
  }
  function halt() { flung = false; vx = vy = 0; resting = true }

  FrameAnimation { running: !flight.resting && !flight.held; onTriggered: flight.step(Math.min(frameTime, 0.05)) }

  function step(dt) {
    if (resting || held) return
    if (flung) {
      const drag = Math.exp(-1.9 * dt)
      vx *= drag; vy *= drag
      if (Math.hypot(vx, vy) < slow) { flung = false; home = restAt(px + vx * 0.28, py + vy * 0.28) }     // where that last speed takes it
    } else {
      const dx = home.x - px, dy = home.y - py
      if (Math.hypot(dx, dy) < 0.5 && Math.hypot(vx, vy) < 8) {
        px = home.x; py = home.y
        halt()
        moved(px, py)
        settled()
        return
      }
      vx += (dx * 30 - vx * 8.5) * dt; vy += (dy * 30 - vy * 8.5) * dt       // a soft spring
    }
    px += vx * dt; py += vy * dt
    if (flung) walls()
    moved(px, py)
  }

  // From one screen to the next, but not out of them all.
  function walls() {
    const at = Motion.screenAt(screens, px, py)
    if (!at) return
    function open(x, y) {
      for (let i = 0; i < screens.length; i++) {
        const q = screens[i]
        if (q !== at && x >= q.x && x < q.x + q.width && y >= q.y && y < q.y + q.height) return true
      }
      return false
    }
    // Through a side only where the whole body fits through.
    const sideways = x => open(x, py - halfH) && open(x, py + halfH), upright = y => open(px - halfW, y) && open(px + halfW, y)
    const left = at.x + halfW, right = at.x + at.width - halfW, top = at.y + halfH, bottom = at.y + at.height - halfH
    if (left > right) px = (left + right) / 2
    else if (px < left && !sideways(at.x - 1)) { px = left; if (vx < 0) vx = bounce(vx) }
    else if (px > right && !sideways(at.x + at.width)) { px = right; if (vx > 0) vx = bounce(vx) }
    if (top > bottom) py = (top + bottom) / 2
    else if (py < top && !upright(at.y - 1)) { py = top; if (vy < 0) vy = bounce(vy) }
    else if (py > bottom && !upright(at.y + at.height)) { py = bottom; if (vy > 0) vy = bounce(vy) }
  }
  function bounce(v) { bumped(Math.abs(v)); return v * -0.55 }
}
