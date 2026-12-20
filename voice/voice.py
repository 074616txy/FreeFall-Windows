"""Local push-to-talk. No recording on startup. Audio stays in memory."""
import ctypes as c
import io
from pathlib import Path
import queue
import subprocess
import sys
import threading
import tkinter as tk
import wave

HERE = Path(__file__).resolve().parent
ENGINE = HERE / "engine/Release"
MODEL = HERE / "ggml-small-q5_1.bin"
RATE = 16000


class Spec(c.Structure):
    _fields_ = [("freq", c.c_int), ("format", c.c_uint16), ("channels", c.c_uint8),
                ("silence", c.c_uint8), ("samples", c.c_uint16), ("padding", c.c_uint16),
                ("size", c.c_uint32), ("callback", c.c_void_p), ("userdata", c.c_void_p)]


class Capture:
    def __init__(self):
        self.lib = c.CDLL(str(ENGINE / "SDL2.dll"))
        self.lib.SDL_GetError.restype = c.c_char_p
        self.device = 0

    def start(self):
        lib = self.lib
        if lib.SDL_InitSubSystem(0x10) == 0:
            spec = Spec(freq=RATE, format=0x8010, channels=1, samples=512)
            self.device = lib.SDL_OpenAudioDevice(None, 1, c.byref(spec), None, 0)
        if not self.device:
            reason = lib.SDL_GetError().decode("utf8", "replace")
            lib.SDL_QuitSubSystem(0x10)
            raise RuntimeError("请检查默认麦克风和 Windows 麦克风权限。 " + reason)
        lib.SDL_PauseAudioDevice(self.device, 0)

    def stop(self):
        if not self.device:
            return b""
        dev, self.device = self.device, 0
        try:
            self.lib.SDL_PauseAudioDevice(dev, 1)
            buf = c.create_string_buffer(2 * RATE * 30)
            size = self.lib.SDL_DequeueAudio(dev, buf, len(buf))
            return buf.raw[:size]
        finally:
            self.lib.SDL_CloseAudioDevice(dev)
            self.lib.SDL_QuitSubSystem(0x10)


def as_wav(pcm):
    if len(pcm) < RATE * 0.6 or max(map(abs, memoryview(pcm).cast("h"))) < 120:
        raise ValueError("没听清，请按住说完再松开，检查麦克风音量。")
    stream = io.BytesIO()
    with wave.open(stream, "wb") as out:
        out.setparams((1, 2, RATE, 0, "NONE", ""))
        out.writeframes(pcm)
    return stream.getvalue()


def recognize(data, lang="zh"):
    result = subprocess.run(
        [ENGINE / "whisper-cli.exe", "-m", MODEL, "-l", lang, "-ng", "-nt", "-np",
         "-otxt", "-of", "-", "-f", "-"], cwd=ENGINE, input=data,
        capture_output=True, timeout=90, creationflags=subprocess.CREATE_NO_WINDOW)
    text = " ".join(result.stdout.decode("utf8").split())
    if result.returncode or not text:
        raise RuntimeError("未识别出文字，请重试或检查语音模型文件。")
    converted = c.create_unicode_buffer(len(text) * 2 + 2)
    if c.windll.kernel32.LCMapStringW(0x804, 0x02000000, text, -1, converted, len(converted)):
        return converted.value
    return text


class Window:
    def __init__(self, root, connected, english=False, preview=False):
        self.en = english
        self.preview = preview
        self.root, self.connected = root, connected
        self.capture = Capture()
        self.events = queue.Queue()
        self.active = None
        self.busy = False
        self.timer = None
        self.result = ""
        root.title("FreeFall  ·  本地语音输入")
        root.configure(bg="#f2f6fb", padx=24, pady=20)
        root.columnconfigure(0, weight=1)
        root.minsize(530, 300)
        self.status = tk.StringVar(value="按住 F8 或下方按钮说话，松开转写。最长 30 秒。")
        self.text = tk.StringVar()
        def label(row, text, **kw):
            tk.Label(root, text=text, bg="#f2f6fb", fg="#192f48",
                     **kw).grid(row=row, column=0, sticky="w", pady=5)
        label(0, "语音输入" if connected else "本地语音测试", font=("Microsoft YaHei", 16, "bold"))
        label(1, "", textvariable=self.status, wraplength=490, justify="left")
        self.hold = tk.Button(root, text="按住说话    F8", bg="#195bcb", fg="white",
                              font=("Microsoft YaHei", 12, "bold"), relief="flat", pady=10)
        self.hold.grid(row=2, column=0, sticky="ew", pady=10)
        self.hold.bind("<ButtonPress-1>", lambda _: self.start("mouse"))
        self.hold.bind("<ButtonRelease-1>", lambda _: self.stop("mouse"))
        self.key_down = False
        root.bind("<KeyPress-F8>", self.key_press)
        root.bind("<KeyRelease-F8>", self.key_release)
        root.bind("<Escape>", lambda _: self.close())
        root.bind("<FocusOut>", lambda _: root.after_idle(self.check_focus))
        self.entry = tk.Entry(root, textvariable=self.text, font=("Microsoft YaHei", 12), width=44)
        self.entry.grid(row=3, column=0, sticky="ew", ipady=7, pady=6)
        self.entry.focus_set()
        label(4, "确认提交后，任务和屏幕画面可能发给 OpenAI。" if connected
              else "仅本机转写，不提交任务。可编辑或复制上方文字。")
        self.accept = tk.Button(root, text="确认并提交任务" if connected else "关闭测试",
                                command=self.confirm, padx=14, pady=4)
        self.accept.grid(row=5, column=0, sticky="e", pady=6)
        root.protocol("WM_DELETE_WINDOW", self.close)
        if preview:
            self.accept.configure(text="Insert text" if english else "填入任务框")
            labels = [w for w in root.winfo_children() if isinstance(w, tk.Label)]
            labels[-1].configure(text="Edit the transcript before submitting." if english else "仅填入任务框，核对后再提交。")
            if english:
                root.title("FreeFall  ·  Local dictation")
                labels[0].configure(text="English dictation")
                self.status.set("Hold F8 or the button to speak. Release to transcribe (30 s max).")
                self.hold.configure(text="Hold to talk    F8")

    def key_press(self, event):
        if not self.key_down:
            self.key_down = True
            self.start("key")

    def key_release(self, event):
        self.key_down = False
        self.stop("key")

    def check_focus(self):
        if self.active and self.root.focus_displayof() is None:
            self.key_down = False
            self.stop(self.active, cancel=True)

    def start(self, source):
        if self.busy or self.active:
            return
        try:
            self.capture.start()
        except Exception as exc:
            self.status.set("Check the default microphone and Windows permissions." if self.en else str(exc))
            return
        self.active = source
        self.text.set("")
        self.accept.configure(state="disabled")
        self.hold.configure(text="Recording · Release to transcribe" if self.en else "正在录音 · 松开转写", bg="#a92b40")
        self.status.set("Press Esc to cancel." if self.en else "正在录音，按 Esc 取消并关闭。")
        self.timer = self.root.after(30000, lambda: self.stop(source))

    def stop(self, source, cancel=False):
        if self.active != source:
            return
        self.active = None
        self.root.after_cancel(self.timer)
        pcm = self.capture.stop()
        self.hold.configure(text="Hold to talk    F8" if self.en else "按住说话    F8", bg="#195bcb")
        if cancel:
            self.status.set("Recording canceled." if self.en else "窗口失去焦点，已取消录音。")
            self.accept.configure(state="normal")
            return
        self.busy = True
        self.status.set("正在本地转写…")
        def worker():
            try:
                data = as_wav(pcm)
                self.events.put((recognize(data, "en") if self.en else recognize(data), "Review and edit your transcript." if self.en else "请核对文字，可直接修改。"))
            except Exception as exc:
                self.events.put(("", "Transcription failed. Check the mic and model." if self.en else str(exc)))
        threading.Thread(target=worker, daemon=True).start()
        self.poll()

    def poll(self):
        try:
            text, msg = self.events.get_nowait()
        except queue.Empty:
            self.root.after(80, self.poll)
            return
        self.busy = False
        self.text.set(text)
        self.status.set(msg)
        self.accept.configure(state="normal")
        self.entry.focus_set()

    def confirm(self):
        if self.active or self.busy:
            return
        if self.connected:
            self.result = self.text.get().strip()
            if not self.result:
                self.status.set("Speak or type a task first." if self.en else "请先说话或输入任务。")
                return
        self.close()

    def close(self):
        self.capture.stop()
        self.root.destroy()


if __name__ == "__main__":
    if sys.argv[1:] == ["--sample"]:
        print(recognize((HERE / "sample.wav").read_bytes()))
    else:
        root = tk.Tk()
        app = Window(root, sys.argv[1:] == ["--task"])
        root.mainloop()
        if app.result:
            print(app.result)

