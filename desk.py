import ctypes
from ctypes import wintypes
import json
from pathlib import Path
import queue
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import messagebox
from voice import voice

BASE = Path(__file__).resolve().parent
PY = Path(r"C:\Program Files\Freefall\brain\python\python.exe")
BG, INK, MUTED, BLUE = "#f1f3fa", "#19243e", "#53627e", "#4849d9"
WHITE, PALE = "#ffffff", "#e7eaff"


def launch(mode, text):
    if not PY.is_file():
        raise FileNotFoundError("Install Freefall 0.3.0 x64 in Program Files")
    flags = subprocess.CREATE_NEW_CONSOLE if mode == "terminal" else subprocess.CREATE_NO_WINDOW
    p = subprocess.Popen([PY, "-I", "-B", "-u", "-X", "utf8", BASE / "codex_bridge.py", "--desk"],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         creationflags=flags, cwd=BASE)
    try:
        p.stdin.write((json.dumps(dict(mode=mode, text=text)) + "\n").encode())
        p.stdin.close()
    except OSError:
        p.kill()
        raise
    return p


class Desk:
    def __init__(self, root):
        self.r = root
        self.en = False
        self.running = None
        self.events = queue.Queue()
        self.logs, self.lines = [], []
        self.answers = []
        self.more = False
        self.msg = ("准备就绪", "Ready")
        self.need_terminal = False
        self.stopped = False
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<Escape>", lambda _: self.stop())
        root.bind("<Control-Return>", lambda _: self.submit())
        root.bind("<F1>", lambda _: self.guide())
        self.help_window = None
        area = wintypes.RECT()
        if not ctypes.windll.user32.SystemParametersInfoW(48, 0, ctypes.byref(area), 0):
            area.right, area.bottom = root.winfo_screenwidth(), root.winfo_screenheight()
        dpi = root.winfo_fpixels("1i") / 96
        # Keep the title bar and the log visible on smaller laptop screens.
        width = area.right - area.left - round(24*dpi)
        height = area.bottom - area.top - round(60*dpi)
        self.scale = min(dpi, width / 790, height / 660)
        self.compact = height < 750*self.scale
        px = self.px
        root.geometry(f"{min(width,px(940))}x{min(height,px(775))}")
        root.minsize(px(770), px(650 if self.compact else 705))
        if (BASE / "desk.ico").exists():
            root.iconbitmap(str(BASE / "desk.ico"))
        self.draw("")
        root.after(70, self.poll)

    def t(self, zh, en):
        return en if self.en else zh

    def px(self, value):
        return round(value * self.scale)

    def draw(self, text):
        for child in self.r.winfo_children():
            child.destroy()
        t = self.t
        px = self.px
        self.r.title("FreeFall  ·  " + t("Windows 适配版","Windows Edition"))
        font = t("Microsoft YaHei UI", "Segoe UI")
        def row(parent, bg=BG, **opts):
            f = tk.Frame(parent, bg=bg, **opts)
            f.pack(fill="x")
            return f
        def label(parent, text, size=10, color=INK, bold=False, **opts):
            w = tk.Label(parent, text=text, font=(font, -px(size), "bold" if bold else "normal"),
                         fg=color, bg=parent["bg"], anchor="w", **opts)
            return w
        def button(parent, text, cmd, bg=PALE, fg=BLUE, side="left"):
            b = tk.Button(parent, text=text, command=cmd, fg=fg, bg=bg, relief="flat",
                          borderwidth=0, padx=px(16), pady=px(8), cursor="hand2", activebackground="#d7dcff",
                          activeforeground=INK, font=(font, -px(16), "bold"))
            b.pack(side=side, padx=px(3))
            return b
        shell = tk.Frame(self.r, bg=BG)
        def content_width(width):
            return min(px(1100),max(px(722),width-px(48)))
        def layout(event):
            if event.widget is self.r:
                shell.place_configure(width=content_width(event.width))
        margin = px(12 if self.compact else 22)
        shell.place(relx=.5, y=margin, anchor="n", width=content_width(self.r.winfo_width()),
                    relheight=1, height=-2*margin)
        self.r.bind("<Configure>", layout)
        head = row(shell)
        icon = tk.Canvas(head, width=px(46), height=px(46), bg=BG, highlightthickness=0)
        icon.pack(side="left", padx=(0,px(12)))
        icon.create_oval(0,0,px(46),px(46),fill=BLUE,outline="")
        for y in (12,21):
            icon.create_line(px(12),px(y+2),px(23),px(y+9),px(34),px(y+2),fill=WHITE,width=px(3),joinstyle="round")
        label(head, "FreeFall", 29, bold=True).pack(side="left")
        edition = label(head, t("Windows 适配版", "Windows Edition"), 15, BLUE, True, padx=px(10),pady=px(4))
        edition.configure(bg=PALE)
        edition.pack(side="left",padx=px(12))
        button(head, t("English", "中文"), self.toggle, WHITE, INK, "right")
        self.help_button = button(head, t("使用指南  F1", "Guide  F1"), self.guide, PALE, BLUE, "right")
        banner = tk.Frame(shell, bg=INK, padx=px(20), pady=px(12))
        banner.pack(fill="x", pady=px(10 if self.compact else 16))
        self.badge = label(banner, "", 18, "#99f4d2", True)
        self.badge.pack(side="left")
        label(banner, t("演练模式  /  不点击、不打字", "Dry run  /  No clicks or typing"), 16, WHITE).pack(side="right")
        card = row(shell, WHITE, padx=px(20), pady=px(14))
        label(card, t("想让 FreeFall 做什么？", "What should FreeFall do?"), 22, bold=True).pack(anchor="w")
        self.entry = tk.Text(card, height=2 if self.compact else 3, wrap="word", font=(font,-px(19)), padx=px(13), pady=px(10),
                             relief="flat", fg=INK, bg="#f6f7fc", insertbackground=BLUE,
                             highlightthickness=1, highlightbackground="#e5e9f4", highlightcolor=BLUE, undo=True)
        self.entry.pack(fill="x", pady=px(11))
        self.entry.insert("1.0", text)
        tools = row(card, WHITE)
        self.mic = button(tools,t("语音输入", "Dictate"), self.dictate)
        self.sample = button(tools,t("填入示例", "Example"), self.example, WHITE, MUTED)
        self.send = button(tools,t("共享屏幕并演练  →", "Share screen & plan  →"), self.submit,BLUE,WHITE,"right")
        label(card, t("提交前会再次确认。屏幕和文字可能发给 OpenAI，并消耗订阅额度。",
                      "You'll be asked first. Screen and text may go to OpenAI and use your plan."),15,MUTED).pack(anchor="w",pady=(px(10),0))
        bar = row(shell, pady=px(12))
        self.demo = button(bar,t("离线演示", "Offline demo"),lambda:self.start("demo"),WHITE,INK)
        self.check = button(bar,t("检查连接", "Check connection"),lambda:self.start("check"),WHITE,INK)
        self.halt = button(bar,t("停止  Esc", "Stop  Esc"),self.stop,"#ffe5e7","#af2442","right")
        panel = tk.Frame(shell,bg=WHITE,padx=px(18),pady=px(10))
        panel.pack(fill="both",expand=True)
        title = row(panel,WHITE)
        self.activity = label(title,"",19,bold=True)
        self.activity.pack(side="left")
        self.raw = button(title,"",self.expand,WHITE,MUTED,"right")
        self.feed = tk.Text(panel, wrap="word", height=4, font=(font,-px(17)), bg=WHITE,
                            relief="flat", fg=INK, spacing3=px(6), padx=2)
        scroll = tk.Scrollbar(panel,command=self.feed.yview)
        scroll.pack(side="right",fill="y")
        self.feed.configure(yscrollcommand=scroll.set)
        self.feed.pack(fill="both",expand=True,pady=(6,0))
        self.refresh()

    def refresh(self):
        busy = bool(self.running)
        for w in (self.demo, self.check, self.mic, self.send, self.sample, self.entry):
            w.configure(state="disabled" if busy else "normal")
        self.halt.configure(state="normal" if busy else "disabled")
        self.raw.configure(text=self.t("返回摘要","Summary") if self.more else self.t("原始日志","Raw log"))
        self.badge.configure(text="●  "+self.t(*self.msg),fg="#ffd08a" if busy else "#99f4d2")
        body = self.logs if self.more else [self.t(*pair) for pair in self.lines]
        self.feed.configure(state="normal")
        self.feed.delete("1.0","end")
        first = not self.lines and not self.logs
        self.activity.configure(text=self.t("第一次使用？从这里开始", "Get started") if first else self.t("运行记录", "Activity"))
        if first:
            self.raw.pack_forget()
            for n, step in enumerate((
                self.t("点「离线演示」看模拟结果，无需登录，也不会共享屏幕。","Try Offline demo. No sign-in or screen sharing required."),
                self.t("想让 AI 看屏幕？先登录 Codex 桌面版，再点「检查连接」。","To use AI, sign in to Codex desktop and click Check connection."),
                self.t("点「填入示例」，核对任务后点「共享屏幕并演练」。","Click Example, review the task, then choose Share screen & plan.")
            ),1):
                self.feed.insert("end",f"{n:02}    ","step")
                self.feed.insert("end",step + ("\n" if n<3 else ""))
            self.feed.tag_configure("step",foreground=BLUE,font=("Segoe UI",-self.px(16),"bold"))
            self.feed.yview_moveto(0)
        else:
            if not self.raw.winfo_manager():
                self.raw.pack(side="right", padx=self.px(3))
            self.feed.insert("end","\n".join(body) or self.t("等待客户端输出…","Waiting for client output…"))
            self.feed.see("end")
        self.feed.configure(state="disabled")

    def guide(self):
        if self.help_window and self.help_window.winfo_exists():
            self.help_window.lift()
            return
        t, px = self.t, self.px
        win = self.help_window = tk.Toplevel(self.r, bg=WHITE)
        win.transient(self.r)
        win.title(t("FreeFall · 使用指南","FreeFall · Guide"))
        win.geometry(f"{px(690)}x{px(600)}")
        win.minsize(px(460),px(370))
        font = t("Microsoft YaHei UI","Segoe UI")
        top = tk.Frame(win,bg=INK,padx=px(22),pady=px(16))
        top.pack(fill="x")
        tk.Label(top,text=t("使用指南","User guide"),bg=INK,fg=WHITE,
                 font=(font,-px(23),"bold")).pack(side="left")
        tk.Button(top,text=t("返回首页","Back"),command=win.destroy,bg=WHITE,fg=BLUE,
                  relief="flat",cursor="hand2",font=(font,-px(16),"bold"),padx=px(12)).pack(side="right")
        page = tk.Text(win,wrap=t("char","word"),font=(font,-px(17)),fg=INK,bg=WHITE,
                       padx=px(24),pady=px(10),spacing2=px(4),relief="flat",cursor="arrow")
        bar = tk.Scrollbar(win,command=page.yview)
        bar.pack(side="right",fill="y")
        page.configure(yscrollcommand=bar.set)
        page.pack(fill="both",expand=True)
        page.tag_configure("title",foreground=BLUE,font=(font,-px(18),"bold"),spacing1=px(14),spacing3=px(5))
        sections = [
            (t("01    不想共享屏幕？先试离线演示","01    Try it without sharing your screen"),
             t("点「离线演示」，在「运行记录」里查看模拟回执。它使用固定脚本，不读取任务框，也不调用模型。演练不会真的点击或打字。",
               "Choose Offline demo and look for simulated acknowledgments in Activity. It uses a fixed script, ignores the task box and makes no model calls. Dry runs never click or type.")),
            (t("02    连接你的 ChatGPT","02    Connect ChatGPT"),
             t("在微软商店版 Codex 桌面应用中登录 ChatGPT，回到这里点「检查连接」。看到「检查完成」再继续。此步骤不会发送屏幕。",
               "Sign in to ChatGPT in Codex desktop from Microsoft Store. Choose Check connection and wait for Check complete. This check sends no screen.")),
            (t("03    输入任务，查看回复","03    Ask about your screen"),
             t("点「填入示例」或输入“请用中文描述当前窗口”。关闭敏感窗口后点「共享屏幕并演练」，阅读提示并自行确认。到「运行记录」查看结果，必要时展开「原始日志」。",
               "Choose Example or type “Describe the current window.” Close sensitive windows, choose Share screen & plan and review the prompt. Check Activity or Raw log for the response.")),
            (t("授权与停止","Consent and stopping"),
             t("整屏、任务和应用文字可能发送给 OpenAI，消耗订阅额度。首次授权若提示需要终端，再点一次共享。在官方终端按回车同意并记住，输入 n 再回车拒绝。点「停止」或在主窗口按 Esc 结束，原生终端内连按两次 Esc。",
               "Your full screen, task and app text may go to OpenAI and use your plan. If prompted for first consent, choose Share again. In the console, Enter accepts and remembers, n then Enter declines. Click Stop or press Esc in the main window, or Esc twice in the console.")),
            (t("如何用语音输入？","How do I dictate?"),
             t("完整版点「语音输入」，在弹窗内按住 F8 或按钮说话，松开转写。核对后点「填入任务框」，仍需手动提交。麦克风权限由你决定。精简版请直接打字。",
               "In Full, choose Dictate. Hold F8 or the button in the dialog and release to transcribe locally. Review and choose Insert text. Submit separately. You control mic access. Lite supports typing only.")),
            (t("启动失败怎么办？","Trouble starting?"),
             t("检查是否完整解压并保留了 _internal 文件夹。需要将官方 Freefall 0.3.0 x64 安装到默认目录。若只有检查连接失败，请确认 Codex 已登录。分享日志前请遮盖个人信息。",
               "Extract the entire folder including _internal. Install Freefall 0.3.0 x64 in the default location. If only the connection check fails, verify your Codex sign-in. Redact personal information before sharing logs."))
        ]
        for title, body in sections:
            page.insert("end",title+"\n","title")
            page.insert("end",body+"\n")
        page.configure(state="disabled")
        page.yview_moveto(0)
        page.focus_set()
        win.bind("<Escape>",lambda _: win.destroy())

    def toggle(self):
        reopen = self.help_window and self.help_window.winfo_exists()
        self.en = not self.en
        self.draw(self.entry.get("1.0","end-1c"))
        if reopen:
            self.guide()

    def expand(self):
        self.more = not self.more
        self.refresh()

    def example(self):
        self.entry.delete("1.0","end")
        self.entry.insert("1.0",self.t("请用中文描述当前屏幕，只说明你能看到的内容。","Describe only what you can see on the current screen in English."))

    def dictate(self):
        if not voice.MODEL.exists():
            messagebox.showinfo("Whisper",self.t("精简版不含语音模型，请使用完整版。","Use the full edition for local dictation."))
            return
        dialog = tk.Toplevel(self.r)
        try:
            v = voice.Window(dialog, True, self.en, True)
        except OSError:
            dialog.destroy()
            messagebox.showerror("Whisper", self.t("未能加载录音组件。","Could not load audio components."))
            return
        dialog.transient(self.r)
        dialog.grab_set()
        self.r.wait_window(dialog)
        if v.result:
            self.entry.insert("end",v.result)

    def submit(self):
        if self.running:
            return
        text = self.entry.get("1.0","end-1c").strip()
        if not text or text.startswith("-") or len(text)>3000:
            messagebox.showinfo("Freefall",self.t("请输入 1 到 3000 个字符，开头不能是短横线。","Enter 1–3000 characters. Do not start with a dash."))
            return
        msg = self.t("本次演练可能立即共享整个屏幕，并将画面、任务和应用中的文字发送给 OpenAI，消耗订阅额度。请关闭敏感窗口。\n\n官方客户端可能记住之前的授权。可点「停止」结束。继续吗？",
                     "This run may immediately share your full screen and send images, task and app text to OpenAI using your plan. Close sensitive windows.\n\nThe client may remember prior consent. Use Stop to end the run. Continue?")
        if self.need_terminal:
            msg += self.t("\n\n官方窗口出现授权提示时，按回车同意并记住，输入 n 回车拒绝。","\n\nAt the official prompt, Enter accepts and remembers. Type n then Enter to decline.")
        if messagebox.askyesno(self.t("确认共享屏幕","Confirm screen sharing"),msg,default="no"):
            self.start("terminal" if self.need_terminal else "task",text)

    def start(self,mode,text=""):
        if self.running:
            return
        self.mode, self.stopped, self.more = mode, False, False
        self.logs, self.answers = [], []
        self.msg = {"demo":("离线演示中","Running offline demo"),"check":("检查连接中","Checking connection"),
                    "task":("正在连接","Connecting"),"terminal":("请查看官方窗口","See official console")}[mode]
        self.lines = [self.msg]
        try:
            self.running = launch(mode,text)
        except OSError as exc:
            self.msg = ("启动失败","Launch failed")
            self.lines.append(("请先将 Freefall 0.3.0 x64 安装到默认目录。","Install Freefall 0.3.0 x64 in the default location."))
            self.logs.append(str(exc))
        else:
            threading.Thread(target=self.read,args=(self.running,),daemon=True).start()
        self.refresh()

    def read(self,p):
        for line in p.stdout:
            self.events.put(line.decode("utf8","replace").strip())
        self.events.put(p.wait())

    def parse(self,s):
        if s.startswith(("FF_REPLY ", "FF_ERROR ")):
            try:
                content = json.loads(s.split(" ",1)[1])
            except ValueError:
                return
            if not isinstance(content,str) or not content.strip():
                return
            self.logs.append(("error: " if s.startswith("FF_ERROR ") else "reply: ")+content)
            if s.startswith("FF_ERROR "):
                self.lines.append(("任务错误 · "+content,"Task error · "+content))
            elif self.mode != "demo":
                self.answer(content)
            return
        self.logs.append(s)
        if "no terminal" in s:
            self.need_terminal = True
            self.lines.append(("需要首次授权。再次点击共享，按官方窗口提示确认或拒绝。","First consent needed. Click Share again to accept or decline in the official console."))
        elif "is sharing" in s:
            self.msg = ("正在共享屏幕","Sharing screen")
            self.lines.append(("正在共享屏幕。点击停止或按 Esc 结束。","Screen sharing active. Click Stop or press Esc."))
        elif s.startswith("consent:"):
            self.lines.append(("官方客户端已确认授权。",s))
        elif s.startswith("ACL +"):
            self.lines.append(("已验证 Codex 文件权限与 OpenAI 签名。",s))
        elif s.startswith("ChatGPT login OK"):
            self.lines.append(("已识别 ChatGPT 登录。",s))
        elif s.startswith("App Server +"):
            self.lines.append(("Codex 服务已连接，MCP 工具检查通过。",s))
        elif s.startswith("connected,"):
            self.lines.append(("连接检查通过，检查时没有发送屏幕。",s))
        elif s.startswith("say: This is a dry run") and self.mode=="demo":
            self.lines.append(("这是预写的演练，鼠标和键盘没有实际动作。",s))
        elif s.startswith(("say:", "done:")):
            self.answer(s.split(":",1)[1].strip())
        elif s.startswith(("plan:", "error:")):
            self.lines.append((s.split(":",1)[1].strip(),s))
        elif "login not detected" in s:
            self.lines.append(("请先在 Codex 中登录 ChatGPT。","Sign in to ChatGPT in Codex first."))
        elif "校验失败" in s or "adapter changed" in s:
            self.lines.append(("请检查 Codex 桌面版安装和 Freefall 版本。","Check Codex desktop installation and Freefall version."))
        elif self.mode in ("task","terminal") and not s.startswith(("session ", "brain verified","hosted services","客户端连接正常","c_","ACL ")):
            self.lines.append((s,s))

    def answer(self,text):
        if text and text not in self.answers:
            self.answers.append(text)
            self.lines.append(("回复 · "+text,"Reply · "+text))

    def poll(self):
        changed = False
        while not self.events.empty():
            value = self.events.get()
            changed = True
            if isinstance(value,str):
                if value:
                    self.parse(value)
                continue
            self.running = None
            if self.stopped:
                self.msg = ("已停止","Stopped")
            elif value:
                self.msg = ("运行未完成","Run incomplete")
                self.lines.append((f"退出码 {value}，详情见原始日志。",f"Exit code {value}. See raw log for details."))
            elif self.mode=="demo":
                n = sum(s.startswith("c_") and "ok=true" in s for s in self.logs)
                self.msg = ("演示结束","Demo finished")
                self.lines.append((f"收到 {n} 条模拟成功回执。未调用模型。",f"{n} simulated acknowledgments. No model call."))
            else:
                if self.mode=="terminal":
                    self.need_terminal = False
                self.msg = ("检查完成","Check complete") if self.mode=="check" else ("本次运行已结束","Run ended")
                if self.mode in ("task","terminal") and not self.answers:
                    self.msg = ("未收到文字回复","No text reply")
                    self.lines.append(("已结束共享。请查看原始日志，或在任务里注明“请用中文直接回答”。",
                                       "Sharing ended. Check the raw log or ask for a direct text answer."))
            self.lines.append(self.msg)
        if changed:
            self.refresh()
        self.r.after(70,self.poll)

    def stop(self):
        if self.running and self.running.poll() is None:
            self.stopped = True
            self.running.kill()

    def close(self):
        self.stop()
        self.r.destroy()


if __name__=="__main__":
    if getattr(sys,"frozen",False):
        ctypes.windll.kernel32.SetDllDirectoryW(None)
    ctypes.windll.user32.SetProcessDPIAware()
    root = tk.Tk()
    desk = Desk(root)
    if sys.argv[1:] == ["--self-test"]:
        root.withdraw()
        assert "离线演示" in desk.feed.get("1.0","end")
        desk.help_button.invoke()
        assert "使用指南" in desk.help_window.title()
        desk.guide()
        desk.example()
        desk.toggle()
        assert "Guide" in desk.help_window.title()
        desk.help_window.destroy()
        assert "Check connection" in desk.feed.get("1.0","end")
        assert desk.en and "中文" in desk.entry.get("1.0", "end")
        desk.start("demo")
        def finish_test():
            if desk.running:
                root.after(100,finish_test)
                return
            assert "5 simulated" in desk.feed.get("1.0","end")
            desk.toggle()
            assert "5 条模拟" in desk.feed.get("1.0","end")
            desk.expand()
            assert "ok=true" in desk.feed.get("1.0","end")
            root.destroy()
        root.after(200,finish_test)
        root.after(30000,lambda: sys.exit(2))
    root.mainloop()
