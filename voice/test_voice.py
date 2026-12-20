"""Offline checks. No real audio device or Codex session."""
import os
import runpy
import time
from pathlib import Path

os.environ["SDL_AUDIODRIVER"] = "dummy"
v = runpy.run_path(str(Path(__file__).with_name("voice.py")))
capture = v["Capture"]()
capture.start()
time.sleep(.45)
pcm = capture.stop()
assert pcm and not any(pcm)
try:
    v["as_wav"](pcm)
except ValueError:
    print("PASS dummy audio, silence rejected")
else:
    raise AssertionError("Silence must not generate a task")

Window = v["Window"]
root = v["tk"].Tk()
root.withdraw()
app = Window(root, True)
app.key_press(None)
app.key_press(None)
app.stop("key", cancel=True)
app.key_release(None)
assert not app.capture.device and not app.result
app.close()
print("PASS cancel, no task")

root = v["tk"].Tk()
root.withdraw()
app = Window(root, True)
app.start("mouse")
app.capture.stop()
app.capture.stop = lambda: b"\x00\x04" * 16000
Window.stop.__globals__["recognize"] = lambda data: "模拟任务" if data.startswith(b"RIFF") else ""
app.stop("mouse")
end = time.monotonic() + 5
while app.busy and time.monotonic() < end:
    root.update()
assert app.text.get() == "模拟任务" and not app.result
app.text.set("修改后的任务")
app.confirm()
assert app.result == "修改后的任务"
print("PASS edit and confirm")
