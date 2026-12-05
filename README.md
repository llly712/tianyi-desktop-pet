# 洛天依 Live2D 桌宠

一个运行在 Windows 桌面上的 Live2D 洛天依桌宠。拖动左上角的名字移动窗口，点底部按钮让洛天依点头或眨眼。

![洛天依 Live2D 桌宠运行截图](assets/live2d-preview.png)

## 快速开始

从 [GitHub Releases](https://github.com/llly712/tianyi-desktop-pet/releases/latest) 下载 Windows 免安装 ZIP，完整解压后双击 `洛天依.exe`。

免安装包需要 Windows 10/11 x64 和 Microsoft Edge WebView2 Runtime。源码运行还需要 Python 3.10 或更新版本。

```bash
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python main.py
```

首次启动会打开无边框透明桌宠窗口。模型、动作和贴图已经放在 `assets/live2d/LuoTianyi-B-v11`，无需联网下载。

## 功能

- Live2D Cubism 3 模型渲染，内置 Idle、Nod、Wink 动作
- 眨眼、注视、呼吸、表情和说话口型驱动
- 无边框桌面窗口，支持置顶、拖动、缩放窗口、最小化和关闭
- 本地陪伴提供预设回复和模型互动，开箱即用，无需密钥
- 连接 AstrBot 后即可使用服务端的 AI 对话，配置保存在 `config.json`
- 可选系统中文语音朗读，音色取决于 Windows 安装的语音

## AstrBot 配置

打开右下角的「设置」，填写 WebSocket 地址并保存即可连接。支持鉴权的服务还可以填写 Bearer Token。随仓库提供的 AstrBot 插件无需 Token。

```json
{
  "ws_url": "ws://127.0.0.1:6186/ws/pet",
  "ws_token": "",
  "browser_tts": true
}
```

清空地址并保存即可回到本地陪伴。源码版的 `config.json` 位于项目根目录，免安装版位于 EXE 旁。已有 PMX 配置会自动切换到内置洛天依模型。要换成自己的 Live2D 模型，可以把 `model_path` 指向完整模型目录中的 `.model3.json`。

## 打包

```bash
.venv\Scripts\python -m pip install "pyinstaller>=6,<7"
.venv\Scripts\python -m PyInstaller tianyi.spec
```

分发或解压时请保留整个 `dist/洛天依` 目录，模型和运行库随包提供。

## 目录说明

```text
index.html / ui.css / ui.js     桌宠 UI 与 Live2D 驱动
app/live2d_app.py               Python 桌面窗口、设置与聊天桥接
assets/live2d/                  PixiJS、Cubism Core 与洛天依模型
app/net.py                      AstrBot WebSocket 客户端
app/config.py                   持久化配置
astrbot_plugin_pet_bridge/      AstrBot 服务端插件
```

## 许可

项目代码沿用 MIT License。模型和 Live2D 运行库按各自文件的授权使用。
