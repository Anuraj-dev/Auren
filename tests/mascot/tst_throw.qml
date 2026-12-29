import QtQuick
import QtTest
import "../../mascot"
import "../../mascot/motion.js" as Motion

// Throwing the mascot. The clock doesn't run here (no window needs it): each test makes the steps.
Item {
  width: 400; height: 400

  readonly property var one: [{ name: "a", x: 0, y: 0, width: 1920, height: 1080 }]
  readonly property var two: one.concat([{ name: "b", x: 1920, y: 0, width: 1280, height: 800 }])

  Component { id: flights; MascotFlight { held: false } }
  SignalSpy { id: settled; signalName: "settled" }
  SignalSpy { id: bumped; signalName: "bumped" }

  Item {
    id: holder
    x: 100; y: 100; width: 96; height: 78
    MascotDragArea { id: area; anchors.fill: parent; coordinateSpace: holder.parent; targetX: holder.x; targetY: holder.y }
  }
  SignalSpy { id: drops; target: area; signalName: "dropped" }

  TestCase {
    name: "MascotThrow"
    when: windowShown

    function flight(screens) {
      const f = createTemporaryObject(flights, parent, { screens: screens })
      settled.target = bumped.target = f
      settled.clear(); bumped.clear()
      return f
    }
    // Steps until it rests. Returns how far it came each way.
    function fly(f) {
      const seen = { left: f.px, right: f.px, top: f.py, bottom: f.py }
      for (let i = 0; i < 3000 && !f.resting; i++) {
        f.step(0.016)
        seen.left = Math.min(seen.left, f.px); seen.right = Math.max(seen.right, f.px)
        seen.top = Math.min(seen.top, f.py); seen.bottom = Math.max(seen.bottom, f.py)
      }
      verify(f.resting)
      return seen
    }

    function test_a_throw_keeps_its_speed_then_stops() {
      const f = flight(one)
      f.release(500, 500, 1000, 0)
      f.step(0.016)
      verify(f.vx > 950)
      const seen = fly(f)
      verify(f.px > 900 && f.px < 1100, f.px)          // about speed / 1.9
      compare(Math.round(f.py), 500)
      compare(settled.count, 1); compare(bumped.count, 0)
    }
    function test_let_go_while_the_hand_brakes_it_stays_there() {
      const f = flight(one)
      f.release(500, 500, 700, -300, one[0])
      fly(f)
      compare(f.px, 500); compare(f.py, 500)
    }
    function test_it_bounces_off_every_edge_data() {
      return [{ tag: "left", vx: -3000, vy: 0 }, { tag: "right", vx: 3000, vy: 0 }, { tag: "top", vx: 0, vy: -3000 }, { tag: "bottom", vx: 0, vy: 3000 }]
    }
    function test_it_bounces_off_every_edge(d) {
      const f = flight(one)
      f.release(960, 540, d.vx, d.vy)
      let turned = false
      while (!f.resting && !turned) { f.step(0.016); turned = f.vx * d.vx + f.vy * d.vy < 0 }
      verify(turned)
      verify(bumped.count >= 1)
      const seen = fly(f)
      verify(seen.left >= f.halfW && seen.right <= 1920 - f.halfW && seen.top >= f.halfH && seen.bottom <= 1080 - f.halfH)
    }
    function test_it_rests_where_all_of_it_fits() {
      const f = flight(one)
      f.release(60, 45, 0, 0, one[0])                  // put down against the corner
      fly(f)
      compare(f.px, f.room.x); compare(f.py, f.room.y)
    }
    function test_it_flies_on_to_the_next_screen() {
      const f = flight(two)
      f.release(1700, 400, 1200, 0)
      fly(f)
      verify(f.px > 1920 + f.room.x, f.px)
      compare(bumped.count, 0)
    }
    function test_where_the_next_screen_is_lower_it_bounces() {
      const f = flight(two)
      f.release(1700, 1000, 1500, 0)                   // screen b ends at 800
      const seen = fly(f)
      verify(seen.right <= 1920 - f.halfW)
      verify(bumped.count >= 1)
    }
    function test_it_rests_between_screens_on_one_of_them() {
      const f = flight(two)
      f.release(1930, 400, 0, 0, two[0])               // the pointer was still on a
      fly(f)
      compare(f.px, 1920 - (f.room.width - f.room.x))
    }
    function test_the_hand_stops_a_flight() {
      const f = flight(one)
      f.release(500, 500, 2000, 0)
      f.step(0.016)
      verify(f.grab())
      const x = f.px
      fly(f)
      fuzzyCompare(f.px, x, 1)
      verify(!f.grab())
    }
    function test_a_screen_smaller_than_the_mascot() {
      const f = flight([{ name: "tiny", x: 0, y: 0, width: 80, height: 60 }])
      f.release(40, 30, 3000, 3000)
      fly(f)
      verify(isFinite(f.px) && isFinite(f.py))
    }
    function test_the_speed_of_a_throw() {
      let path = []
      for (let i = 0; i <= 10; i++) path = Motion.follow(path, 1000 + i * 10, 100 + i * 10, 50)
      const v = Motion.velocity(path, 3800)
      fuzzyCompare(v.x, 1000, 1); compare(v.y, 0)
      compare(Motion.velocity(path, 600).x, 600)
      path = Motion.follow(path, 1500, 200, 50)        // it lay still before the button came up
      compare(Motion.velocity(path, 3800).x, 0)
    }
    function test_the_drag_area_tells_the_speed() {
      drops.clear()
      mousePress(area, 40, 40, Qt.LeftButton)
      for (let i = 1; i <= 6; i++) { mouseMove(area, 40 + i * 15, 40); wait(12) }
      mouseRelease(area, 130, 40, Qt.LeftButton)
      compare(drops.count, 1)
      verify(drops.signalArguments[0][0] > 300, drops.signalArguments[0][0])
      drops.clear()
      mousePress(area, 40, 40, Qt.LeftButton)
      mouseMove(area, 90, 40)
      wait(200)
      mouseRelease(area, 90, 40, Qt.LeftButton)
      compare(drops.signalArguments[0][0], 0)          // held still, then put down
      drops.clear()
      mousePress(area, 40, 40, Qt.LeftButton)
      mouseMove(area, 60, 40); mouseMove(area, 120, 40)
      area.cancelDrag()
      compare(drops.signalArguments[0][0], 0)
      mouseRelease(area, 120, 40, Qt.LeftButton)
    }
  }
}
