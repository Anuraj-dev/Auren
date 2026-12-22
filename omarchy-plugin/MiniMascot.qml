import QtQuick

// The mascot at bar size, in pixels (one unit = 1 px on a 16 px canvas): Auren, Veyra or Neri.
// Bar colour when idle, the mascot's own colour while auren works, amber and still on errors, dim with
// shut eyes when off. Bobs while active, quicker while listening.
Item {
  id: m

  property string kind: "auren"       // auren, veyra, neri
  property string mood: "idle"        // off, idle, listening, thinking, working, speaking, error, awaiting
  property color foreground: "white"
  readonly property bool active: mood !== "idle" && mood !== "off"
  readonly property bool lit: active || mood === "awaiting"
  readonly property bool off: mood === "off"
  readonly property color brand: kind === "veyra" ? "#A08BF7" : kind === "neri" ? "#8C86E8" : "#6F92D8"
  readonly property color skin: off ? Qt.darker(foreground, 1.9) : mood === "error" ? "#FFA45C" : lit ? brand : foreground
  readonly property real u: Math.max(1, Math.floor(width / 16))

  // [x, y, w, h, role]. Roles: s skin, e eye, v visor, l LED (Auren's eyes), g gold (antenna),
  // t tail tip, h thruster, f Neri's face, a the gold tips of her arms
  readonly property var pixels: {
    var listen = mood === "listening"
    if (kind === "veyra") return [
      [3, 0, 1, 1, "s"], [3, 1, 2, 1, "s"], [3, 2, 3, 1, "s"], [12, 0, 1, 1, "s"], [11, 1, 2, 1, "s"], [10, 2, 3, 1, "s"],
      [3, 3, 10, 1, "s"], [2, 4, 12, 5, "s"], [3, 9, 10, 1, "s"],
      [14, 6, 1, 3, "s"], [15, 3, 1, 4, "t"],
      off ? [5, 6, 2, 1, "e"] : [5, 5, 2, 2, "e"], off ? [9, 6, 2, 1, "e"] : [9, 5, 2, 2, "e"],
      [5, 10, 2, 1, "s"], [9, 10, 2, 1, "s"]
    ]
    if (kind === "neri") return [
      [5, 0, 6, 1, "s"], [3, 1, 10, 1, "s"], [2, 2, 12, 2, "s"], [1, 4, 14, 2, "s"], [1, 6, 2, 1, "s"], [13, 6, 2, 1, "s"],
      [4, 4, 8, 4, "f"], [5, 8, 6, 1, "f"],
      off ? [5, 6, 2, 1, "e"] : [5, 5, 2, 2, "e"], off ? [9, 6, 2, 1, "e"] : [9, 5, 2, 2, "e"],
      [3, 8, 1, 2, "s"], [2, 10, 1, 1, "a"],
      [6, 9, 1, 2, "s"], [6, 11, 1, 1, "a"], [9, 9, 1, 2, "s"], [9, 11, 1, 1, "a"],
      listen ? [12, 8, 3, 1, "s"] : [12, 8, 1, 2, "s"], listen ? [15, 7, 1, 1, "a"] : [13, 10, 1, 1, "a"]
    ]
    return [
      [7, 0, 2, 2, "g"],
      [4, 2, 8, 1, "s"], [3, 3, 10, 6, "s"], [4, 9, 8, 1, "s"],
      [5, 4, 6, 3, "v"],
      off ? [6, 6, 1, 1, "v"] : [6, 4, 1, 2, "l"], off ? [9, 6, 1, 1, "v"] : [9, 4, 1, 2, "l"],
      [0, 5, 2, 2, "s"], listen ? [14, 3, 2, 2, "s"] : [14, 5, 2, 2, "s"],
      [7, 11, 2, 1, "h"]
    ]
  }
  readonly property int rows: kind === "veyra" ? 11 : 12

  function colorOf(role) {
    switch (role) {
      case "e": return "#1d1310"
      case "v": return "#151a26"
      case "l": return lit ? "#FFD15C" : off ? "#151a26" : foreground
      case "g": return lit ? "#F5B83D" : skin
      case "t": return lit ? "#FFF3FA" : skin
      case "f": return lit && mood !== "error" ? "#F3C6D8" : Qt.darker(skin, 1.3)
      case "a": return lit ? "#FFC861" : skin
      case "h": return active ? "#7FDBFF" : "transparent"
    }
    return skin
  }

  property real bob: 0
  SequentialAnimation on bob {
    running: m.active && m.mood !== "error"
    loops: Animation.Infinite
    NumberAnimation { to: -1; duration: m.mood === "listening" ? 180 : 320; easing.type: Easing.OutQuad }
    NumberAnimation { to: 0; duration: m.mood === "listening" ? 180 : 320; easing.type: Easing.InQuad }
    onRunningChanged: if (!running) m.bob = 0
  }

  Item {
    width: 16 * m.u
    height: m.rows * m.u
    anchors.centerIn: parent
    anchors.verticalCenterOffset: Math.round(m.bob) * m.u
    Repeater {
      model: m.pixels
      Rectangle {
        required property var modelData
        x: modelData[0] * m.u
        y: modelData[1] * m.u
        width: modelData[2] * m.u
        height: modelData[3] * m.u
        color: m.colorOf(modelData[4])
      }
    }
  }
}
