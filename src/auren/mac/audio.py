"""The microphone and the speaker on macOS, through sounddevice (PortAudio on Core Audio).

Mic and Player stand in for the `pw-record` and `pw-cat` processes the Linux code starts, with the parts of the
process interface that ears.py and voice.py use. Mic records the system default inside the daemon, so it opens
at once. A chosen input is recorded by this module run as a fresh process: PortAudio caches its device list at
initialization, and refreshing it in the daemon would interrupt playback.
"""

from __future__ import annotations

import asyncio
import json
import sys
import threading
from collections import Counter
from urllib.parse import quote


def input_devices(devices) -> dict[str, tuple[str, int]]:
    # shortcut: identical names follow enumeration order, use Core Audio UIDs if PortAudio exposes them.
    seen = Counter()
    result = {}
    for device in devices:
        if device["max_input_channels"] > 0:
            name = device["name"]
            seen[name] += 1
            key = f"mac:{seen[name]}:{quote(name, safe='')}"
            label = name if seen[name] == 1 else f"{name} ({seen[name]})"
            result[key] = (label, device["index"])
    return result


def main() -> None:
    import sounddevice as sd

    devices = input_devices(sd.query_devices())
    if len(sys.argv) == 1:
        print(json.dumps({key: label for key, (label, _) in devices.items()}))
        return
    _, key, rate = sys.argv
    device = devices.get(key, ("", None))[1]
    with sd.RawInputStream(device=device, samplerate=int(rate), channels=1, dtype="int16", blocksize=800) as stream:
        # Signal a successful open before the daemon starts the speech session.
        sys.stdout.buffer.write(b"1")
        sys.stdout.buffer.flush()
        while True:
            data, _ = stream.read(800)
            sys.stdout.buffer.write(data)
            sys.stdout.buffer.flush()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass


class Mic:
    """16-bit mono from the default input, read like a process's stdout."""

    def __init__(self, rate: int, block: int = 800):
        import sounddevice as sd

        self.loop = asyncio.get_running_loop()
        self.returncode: int | None = None
        self.stdout = self
        self._queue: asyncio.Queue[bytes | None] = asyncio.Queue()
        self._buf = bytearray()
        self._eof = False
        try:
            self._stream = sd.RawInputStream(samplerate=rate, channels=1, dtype="int16", blocksize=block,
                                             callback=self._heard)
            self._stream.start()
        except Exception as e:  # noqa: BLE001 - PortAudio errors have their own type
            raise RuntimeError(f"couldn't open the microphone: {e}") from None

    def _heard(self, data, frames, when, status) -> None:      # PortAudio's thread
        self.loop.call_soon_threadsafe(self._queue.put_nowait, bytes(data))

    async def read(self, n: int) -> bytes:
        while len(self._buf) < n and not self._eof:
            chunk = await self._queue.get()
            if chunk is None:
                self._eof = True
            else:
                self._buf.extend(chunk)
        out = bytes(self._buf[:n])
        del self._buf[:n]
        return out

    def _close(self) -> None:
        if self.returncode is not None:
            return
        self.returncode = 0
        try:
            self._stream.stop()
            self._stream.close()
        except Exception:  # noqa: BLE001
            pass
        self.loop.call_soon_threadsafe(self._queue.put_nowait, None)

    def send_signal(self, sig) -> None:
        self._close()

    def kill(self) -> None:
        self._close()

    async def wait(self) -> int:
        return self.returncode if self.returncode is not None else 0


class Player:
    """32-bit float mono to the default output. Writes don't block: the audio is queued and played by
    PortAudio's callback. close() then wait() lets it finish; kill() cuts it off."""

    def __init__(self, rate: int):
        import sounddevice as sd

        self.stdin = self
        self._buf = bytearray()
        self._lock = threading.Lock()
        self._closed = False
        self._killed = False
        self._drained = threading.Event()
        self._teardown = threading.Lock()
        self._done = False
        self._stream = sd.RawOutputStream(samplerate=rate, channels=1, dtype="float32", callback=self._play)
        self._stream.start()

    def _play(self, out, frames, when, status) -> None:     # PortAudio's thread
        n = len(out)
        with self._lock:
            chunk = bytes(self._buf[:n])
            del self._buf[:n]
            done = self._closed and not self._buf
        out[:len(chunk)] = chunk
        if len(chunk) < n:
            out[len(chunk):] = b"\0" * (n - len(chunk))
        if done:
            self._drained.set()

    # the stdin side
    def write(self, data: bytes) -> int:
        if self._killed:
            raise BrokenPipeError("the player was stopped")
        with self._lock:
            self._buf.extend(data)
        return len(data)

    def flush(self) -> None:
        if self._killed:
            raise BrokenPipeError("the player was stopped")

    def close(self) -> None:
        with self._lock:
            self._closed = True
            if not self._buf:
                self._drained.set()

    # the process side
    def wait(self, timeout: float | None = None) -> int:
        self._drained.wait(timeout)
        self._finish()
        return 0

    def poll(self) -> int | None:
        return 0 if self._killed or self._drained.is_set() else None

    def kill(self) -> None:
        self._killed = True
        with self._lock:
            self._buf.clear()
            self._closed = True
        self._drained.set()
        self._finish(abort=True)

    def _finish(self, abort: bool = False) -> None:
        """Stop and close the stream, once: wait() (the speaking thread) and kill() (a cancel) can both get
        here at the same time, and PortAudio mustn't close one stream from two threads. abort drops what the
        device still has queued; stop plays it out."""
        with self._teardown:
            if self._done:
                return
            self._done = True
            try:
                (self._stream.abort if abort else self._stream.stop)()
                self._stream.close()
            except Exception:  # noqa: BLE001 - the device went away
                pass
