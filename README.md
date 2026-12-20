# FreeFall · Windows 适配版

给 [Freefall](https://github.com/walidboulanouar/freefall) Windows 预览版加一个中英双语窗口，支持本地语音输入和 Codex 桌面版连接。这是独立维护的非官方启动器，与上游项目和 OpenAI 无隶属关系。

**Windows Edition** is an unofficial bilingual launcher for the [upstream Freefall project](https://github.com/walidboulanouar/freefall). It adds a Windows desktop interface, optional local dictation and a Codex desktop bridge. Independent of the upstream team and OpenAI.

**[下载 / Downloads](https://github.com/074616txy/FreeFall-Windows/releases/latest)** · [使用指南 / Guide](Quickstart.txt) · [上游项目 / Upstream](https://github.com/walidboulanouar/freefall)

| Windows x64 | 输入方式 / Input | 下载 / Download |
| --- | --- | --- |
| Lite | 键盘 / Keyboard | [Lite ZIP · 28 MB](https://github.com/074616txy/FreeFall-Windows/releases/download/v0.2.2/FreeFall-Windows-0.2.2-Lite-x64.zip) |
| Full | 键盘和本地中英文听写 / Keyboard and local Mandarin or English dictation | [Full ZIP · 232 MB](https://github.com/074616txy/FreeFall-Windows/releases/download/v0.2.2/FreeFall-Windows-0.2.2-Full-x64.zip) |

两个包都不需要另装 Python。下载后请核对 [SHA256](https://github.com/074616txy/FreeFall-Windows/releases/download/v0.2.2/SHA256SUMS.txt)。应用未签名，需要单独安装下方的官方 Windows 客户端。

Neither ZIP requires a separate Python install. Verify the checksums above. Builds are unsigned and require the upstream Windows client.

### 快速开始

1. 将 [Freefall 0.3.0 x64](https://github.com/walidboulanouar/freefall/releases/tag/v0.3.0) 的 MSI 安装到默认目录。
2. 完整解压适配版，双击 **FreeFall.exe**。点右上角「使用指南」或按 F1 查看帮助。先点「离线演示」，无需账号、录音或屏幕共享。
3. 使用模型时，安装并登录 Microsoft Store 版 Codex，再点「检查连接」。完整版可按住 F8 在语音窗口听写，核对后填入任务框。

**用谁的账号？** 启动器调用运行电脑上的 Codex，使用当前 Windows 用户已经登录的 ChatGPT 账号。下载包不含账号、订阅凭据或 API Key。共用电脑时请先核对 Codex 登录身份。

**会发送什么？** 语音由本地 Whisper 转成文字。提交真实任务可能将整个屏幕、应用文字和指令发送给 OpenAI，消耗当前账号的额度。演练模式不会自动点击或打字。授权前请关闭含隐私信息的窗口。首次授权可能需要在原生终端确认，客户端会记住已同意的服务。

**实测范围** 在一台 Windows x64 电脑上，v0.2.2 已通过 Codex 返回中文桌面描述。桌面快捷方式不能证明应用正在运行。离线演示是预设动作，语音转写使用中英文合成样音测试。

### Quick start

Install [Freefall 0.3.0 x64](https://github.com/walidboulanouar/freefall/releases/tag/v0.3.0) in its default location. Extract the full launcher folder and open **FreeFall.exe**. Choose English in the upper right. Press F1 for the guide and try Offline demo without a login or capture. For real tasks, sign in to Codex desktop from Microsoft Store and use Check connection.

Dry runs do not click or type. Real requests can share your full screen, app text and instructions with OpenAI and use your subscription. Close sensitive windows first. The native client may ask for consent in a console. See the [bilingual guide](Quickstart.txt).

**Account and data.** The launcher runs Codex on your PC using the ChatGPT account signed in under your Windows profile. No account, subscription credentials or API keys are bundled. Check the active account on shared PCs. Whisper transcribes speech locally. The client remembers approved recipients.

**Test scope.** Version 0.2.2 returned a Chinese desktop description on one Windows x64 PC using Codex. Visible shortcuts do not establish which apps are running. The offline demo is scripted. Dictation was tested with synthesized Mandarin and English samples.

### Build on Windows x64

Use Python 3.12 with Tk. The launcher depends on the installed upstream runtime. Windows package identity, signature, permissions and the upstream adapter hash are checked before connecting to Codex. Updates can require a bridge update.

~~~powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install pyinstaller==6.22.3
.\.venv\Scripts\python.exe -m PyInstaller FreeFall.spec
.\.venv\Scripts\python.exe package.py
.\dist\FreeFall\FreeFall.exe --self-test
~~~

For the Full package, download [whisper-bin-x64.zip](https://github.com/ggml-org/whisper.cpp/releases/download/b5907/whisper-bin-x64.zip) and [ggml-small-q5_1.bin](https://huggingface.co/ggerganov/whisper.cpp/resolve/5359861c739e955e79d9a303bcbc70fb988958b1/ggml-small-q5_1.bin). Run the packaging command with both file paths, ZIP first. The script verifies their SHA256 hashes. Start with a fresh build directory.

### Scope and attribution

Launcher v0.2.2 targets upstream v0.3.0. Offline tests exercise scripted actions and language switching. Check [third-party notices](licenses/) before redistribution. The upstream license applies to upstream code.


