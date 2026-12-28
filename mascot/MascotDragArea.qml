import QtQuick
import "motion.js" as Motion

// Measure every event on the original surface, even after the mascot leaves it.
MouseArea {
  id: root
  required property Item coordinateSpace
  required property real targetX
  required property real targetY

  property bool dragging: false
  readonly property bool held: gestureButton !== Qt.NoButton
  property int gestureButton: Qt.NoButton
  property point pressPosition: Qt.point(0, 0)
  property point grabOffset: Qt.point(0, 0)
  property var path: []              // where the pointer was just now: how fast it lets go

  signal moved(real pointerX, real pointerY)
  signal dropped(real speedX, real speedY)     // px a second; a cancelled drag has none
  signal tapped(int button)

  hoverEnabled: true
  acceptedButtons: Qt.LeftButton | Qt.RightButton
  preventStealing: true
  cursorShape: dragging ? Qt.ClosedHandCursor : Qt.PointingHandCursor

  function updatePosition(mouse) {
    if (gestureButton !== Qt.LeftButton) return
    var p = mapToItem(coordinateSpace, mouse.x, mouse.y)
    var dx = p.x - pressPosition.x, dy = p.y - pressPosition.y
    if (!dragging && dx * dx + dy * dy <= drag.threshold * drag.threshold) return
    dragging = true
    path = Motion.follow(path, Date.now(), p.x, p.y)
    moved(p.x, p.y)
  }

  function cancelDrag() { endDrag(0, 0) }
  function endDrag(speedX, speedY) {
    var wasDragging = dragging
    dragging = false
    gestureButton = Qt.NoButton
    if (wasDragging) dropped(speedX, speedY)       // keep the last valid position; cancellation is never a click
  }

  onPressed: (mouse) => {
    if (held) return                 // another button mustn't overwrite an active gesture
    gestureButton = mouse.button
    if (mouse.button !== Qt.LeftButton) return
    path = []
    pressPosition = mapToItem(coordinateSpace, mouse.x, mouse.y)
    grabOffset = Qt.point(pressPosition.x - targetX, pressPosition.y - targetY)
  }
  onPositionChanged: (mouse) => updatePosition(mouse)
  onReleased: (mouse) => {
    if (mouse.button !== gestureButton) return
    updatePosition(mouse)            // include motion delivered with the release event
    var wasDragging = dragging, speed = Motion.velocity(path, 3800)
    endDrag(speed.x, speed.y)
    if (!wasDragging && mouse.x >= 0 && mouse.x < width && mouse.y >= 0 && mouse.y < height)
      tapped(mouse.button)
  }
  onCanceled: cancelDrag()
  onEnabledChanged: if (!enabled) cancelDrag()
  onVisibleChanged: if (!visible) cancelDrag()
}
