"""Process-local Windows adapter for Freefall 0.3.0. Default is connection check only."""
import asyncio
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
CLIENT = Path(r"C:\Program Files\Freefall\bin\freefall-windows.exe")
SYSTEM = Path(r"C:\Windows\System32")
KEEP = {"SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "TEMP", "TMP", "USERPROFILE",
        "LOCALAPPDATA", "APPDATA", "PROGRAMFILES", "PROGRAMDATA", "USERNAME",
        "COMSPEC", "PATHEXT", "PROCESSOR_ARCHITECTURE", "NUMBER_OF_PROCESSORS"}
for key in list(os.environ):
    if key.upper() not in KEEP | {"PATH"}:
        del os.environ[key]

from freefall.config import Config
from freefall.providers import chatgpt, get_provider
from freefall.safety.egress import keep_unnamed_local
from freefall.server import Hub, Session, listen, ws_logger


def forward_results():
    # One private Hub per GUI worker. Never forward images or task history.
    original = Session.emit
    seen = set()

    async def relay(self, kind, **data):
        text = None
        if kind == "task.updated" and data.get("state") == "done" and data.get("origin") == "user":
            notes = data.get("notes") or []
            if notes and notes[-1] not in ("done", "asked"):
                text = notes[-1]
        elif kind == "say":
            text = data.get("text")
        elif kind == "error":
            text = data.get("message")
        if isinstance(text, str) and text.strip() and text not in seen:
            seen.add(text)
            prefix = "FF_ERROR " if kind == "error" else "FF_REPLY "
            print(prefix + json.dumps(text.strip()), flush=True)
        return await original(self, kind, **data)

    Session.emit = relay


def verified_cli():
    digest = hashlib.sha256(Path(chatgpt.__file__).read_bytes()).hexdigest()
    if digest != "c400d8eb7b06f41b01e2a01c3aa9ff8fa6b6d186accb15d091224db2ae445f19":
        raise RuntimeError("Freefall adapter changed. Review compatibility before use.")
    check = subprocess.run(
        [SYSTEM / "WindowsPowerShell/v1.0/powershell.exe", "-NoProfile", "-NonInteractive",
         "-File", ROOT / "verify-codex.ps1"], stdout=subprocess.PIPE, timeout=60)
    if check.returncode:
        sys.exit(f"Codex 路径或安全校验失败（退出码 {check.returncode}），请查看上方 PowerShell 报错。")
    exe = check.stdout.decode("ascii").strip()
    if not Path(exe).is_absolute() or Path(exe).name.lower() != "codex.exe":
        raise RuntimeError("Invalid CLI selection")
    return exe


def install_adapter(exe):
    os.environ["PATH"] = os.pathsep.join([str(Path(exe).parent), str(SYSTEM)])

    def find(config=None, env=None, home=None):
        requested = getattr(config, "codex_bin", "") or (env or {}).get("FREEFALL_CODEX_BIN")
        return exe if not requested or requested == exe else None

    def windows_env(codex, env=None, home=None):
        if codex != exe:
            raise RuntimeError("Refusing an unverified executable")
        return {k: v for k, v in os.environ.items() if k.upper() in KEEP | {"PATH"}}

    chatgpt.find_codex = find
    chatgpt.child_env = windows_env


async def run_client(cfg, interactive, request=None):
    token = secrets.token_hex(32)
    hub = Hub(cfg, owner_token=token)
    async with listen(hub.websocket, "127.0.0.1", 0, max_size=8 << 20,
                      origins=[None], logger=ws_logger()) as server:
        url = f"ws://127.0.0.1:{server.sockets[0].getsockname()[1]}/v1/session"
        env = dict(os.environ, FREEFALL_OWNER_TOKEN=token, FREEFALL_OWNER_BRAIN=url)

        async def client(*args):
            proc = await asyncio.create_subprocess_exec(
                CLIENT, "--brain", url, *args, env=env,
                stdin=asyncio.subprocess.DEVNULL if "--fake" in args else None)
            try:
                return await proc.wait()
            finally:
                if proc.returncode is None:
                    proc.kill()
                    await proc.wait()

        if await asyncio.wait_for(client("--fake"), 20):
            raise RuntimeError("Windows client connection failed")
        print("客户端连接正常。尚未发起模型任务。", flush=True)
        if request:
            if request["mode"] == "demo":
                code = await asyncio.wait_for(client("--fake", "--mode", "dry-run", "--text", "hi", "--seconds", "8"), 25)
            else:
                task = request["text"].strip()
                if not task or task.startswith("-") or len(task) > 3000:
                    raise ValueError("Invalid task")
                if request["mode"] == "terminal":
                    # This process has a real console for the official first-run question.
                    with open("CONIN$", "rb", buffering=0) as con, open("CONOUT$", "wb", buffering=0) as out:
                        proc = await asyncio.create_subprocess_exec(
                            CLIENT, "--brain", url, "--mode", "dry-run", "--text", task,
                            env=env, stdin=con, stderr=out, stdout=out)
                        code = await proc.wait()
                else:
                    code = await client("--mode", "dry-run", "--text", task)
            if code:
                raise SystemExit(code)
            return
        if not interactive:
            return
        print("下一步可能截屏并向 ChatGPT 发送任务和画面，消耗订阅额度。仅演练，不点击或打字。")
        print("请先关闭敏感窗口。后续授权由你在客户端自行确认。")
        if (await asyncio.to_thread(input, "输入 START 进入任务模式，回车退出 > ")).strip() != "START":
            print("已退出，未提交任务。")
            return
        if not sys.stdin.isatty():
            raise RuntimeError("Interactive console required for tasks")
        while True:
            task = (await asyncio.to_thread(input, "输入任务，输入 /v 打开语音，回车退出 > ")).strip()
            if not task:
                break
            if task.lower() == "/v":
                python = Path.home() / "AppData/Local/Programs/Python/Python312/python.exe"
                try:
                    voice = await asyncio.create_subprocess_exec(
                        python, "-I", "-B", "-X", "utf8", ROOT / "voice/voice.py", "--task",
                        stdout=asyncio.subprocess.PIPE)
                    output, _ = await voice.communicate()
                except OSError as exc:
                    print(f"语音窗口启动失败：{exc}")
                    continue
                if voice.returncode:
                    print("语音窗口异常退出，未提交。")
                    continue
                task = output.decode("utf8").strip()
                if not task:
                    print("已取消语音任务。")
                    continue
            if task.startswith("-"):
                print("任务不能以 - 开头。")
                continue
            code = await client("--mode", "dry-run", "--text", task)
            if code:
                print(f"任务已停止，客户端退出码 {code}")
                break


async def main(interactive, work, request=None):
    if request and request["mode"] == "demo":
        cfg = Config(provider="fake:demo", decider="local", dry_run=True,
                     data_dir=work, log_sessions=False)
        cfg.kept_local += keep_unnamed_local(cfg, "Local checks only")
        return await run_client(cfg, False, request)
    exe = verified_cli()
    install_adapter(exe)
    cfg = Config(provider="chatgpt:default", decider="local", dry_run=True,
                 codex_bin=exe, data_dir=work, log_sessions=False)
    cfg.kept_local += keep_unnamed_local(cfg, "Local checks only")
    provider = get_provider(cfg.provider, cfg)
    if provider.codex_bin != exe or chatgpt.find_codex(env={"FREEFALL_CODEX_BIN": "bad.exe"}):
        raise RuntimeError("Codex path validation failed")
    print("ACL + OpenAI signature OK", subprocess.check_output(
        [exe, "--version"], stderr=subprocess.DEVNULL, timeout=15, text=True).strip(), flush=True)
    if chatgpt.login_status(exe) != "chatgpt":
        raise RuntimeError("ChatGPT login not detected. No sign-in attempted.")
    print("ChatGPT login OK", flush=True)
    try:
        await asyncio.wait_for(provider.warm(), 90)
        session = await provider._client()
        if session.account.get("type") != "chatgpt":
            raise RuntimeError("App Server did not confirm ChatGPT login")
        print("App Server + account/read + MCP checks OK", flush=True)
        await run_client(cfg, interactive, request)
    finally:
        await chatgpt.close_all()


def contain_children():
    # A per-worker Windows job releases capture and stops Codex even on forced exit.
    import ctypes as c
    k = c.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype = c.c_void_p
    handle = c.c_void_p(k.CreateJobObjectW(None, None))
    info = c.create_string_buffer(144)  # x64 JOBOBJECT_EXTENDED_LIMIT_INFORMATION
    c.c_uint32.from_buffer(info, 16).value = 0x2000
    if not handle.value or not k.SetInformationJobObject(handle, 9, info, len(info)) or not k.AssignProcessToJobObject(handle, c.c_void_p(-1)):
        raise c.WinError(c.get_last_error())


if __name__ == "__main__":
    try:
        request = None
        if sys.argv[1:] == ["--desk"]:
            contain_children()
            request = json.loads(sys.stdin.readline())
            if request["mode"] not in ("demo", "check", "task", "terminal"):
                sys.exit(2)
            if request["mode"] == "check":
                request = None
            else:
                forward_results()
        with tempfile.TemporaryDirectory(prefix="freefall-codex-") as work:
            asyncio.run(main(sys.argv[1:] == ["--interactive"], work, request))
    except KeyboardInterrupt:
        sys.exit(130)


