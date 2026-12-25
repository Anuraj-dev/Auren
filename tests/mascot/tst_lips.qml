import QtQuick
import QtTest
import "../../mascot/mascots/neri"

// Neri's mouth takes the shape it is told (jaw, lips), and moves fast enough to shut between syllables.
Item {
  width: 400; height: 400

  Neri { id: neri; mood: "speaking"; level: 0.8; jaw: 0; lips: 0.5 }

  TestCase {
    name: "NeriLips"
    when: windowShown

    function test_the_mouth_follows_jaw_and_lips_not_loudness() {
      tryVerify(() => neri.wSpeak > 0.99)
      wait(300)
      verify(neri.mouthO < 0.05)            // loud, but "mm": shut
      neri.jaw = 1
      tryVerify(() => neri.mouthO > 0.9, 400)
      neri.lips = 1
      tryVerify(() => neri.mouthW > 0.9, 500)
      neri.lips = 0
      tryVerify(() => neri.mouthW < 0.1, 500)
      neri.jaw = 0
      tryVerify(() => neri.mouthO < 0.1, 400)
    }
  }
}
