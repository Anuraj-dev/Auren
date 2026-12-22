import QtQuick
import QtQuick.Window

// One tentacle: a straight painted picture that arm.vert bends along the curve a, b, c, d.
// It covers the whole stage, since the curve can go anywhere on it.
ShaderEffect {
  required property var m
  required property Item source
  property vector4d ab: Qt.vector4d(8, 9, 8, 11)      // stage units
  property vector4d cd: Qt.vector4d(8, 13, 8, 16)
  property real thick: 1.42
  property real from: 0
  property real glow: 0
  property real shade: 0
  property real wave: 0
  property real phase: 0
  readonly property real grey: m.off ? 1 : 0
  readonly property real u: m.u
  readonly property real lod: Math.max(0, Math.log(110 / (thick * u * Screen.devicePixelRatio)) / Math.LN2)
  width: 16 * u
  height: 19 * u
  mesh: GridMesh { resolution: Qt.size(2, 32) }
  vertexShader: "arm.vert.qsb"
  fragmentShader: "arm.frag.qsb"
}
