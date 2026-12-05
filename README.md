# 洛天依 Live2D 桌宠

一个运行在 Windows 桌面上的 Live2D 洛天依桌宠。项目把原来的 PMX/OpenGL 渲染层替换成 PixiJS + Live2D Cubism 运行时，保留 AstrBot WebSocket 接入，并提供不需要密钥的本地聊天模式。

## 快速开始

需要 Windows 10/11、Python 3.10 或更新版本，以及系统中的 Microsoft Edge WebView2 Runtime。

```bash
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python main.py
```

首次启动会打开无边框透明桌宠窗口。模型、动作和贴图已经放在 `assets/live2d/LuoTianyi-B-v11`，无需联网下载。

## 功能

- Live2D Cubism 3 模型渲染，内置 Idle、Nod、Wink 动作
- 眨眼、注视、呼吸、表情和说话口型驱动
- 半透明玻璃感聊天面板，支持快捷动作、设置、最小化和关闭
- 没有任何密钥也能使用本地模式聊天
- 可选连接 AstrBot WebSocket，配置保存在 `config.json`
- 使用浏览器系统语音朗读回复，不依赖第三方 TTS Key
- PyInstaller 单文件夹构建配置已经更新

## AstrBot 配置

打开桌宠右下角的“设置”，填写 WebSocket 地址和 Token 后保存。也可以直接编辑 `config.json`。

```json
{
  "ws_url": "ws://127.0.0.1:6186/ws/pet",
  "ws_token": "",
  "browser_tts": true
}
```

如果 `ws_url` 留空，桌宠会保持本地模式，不会反复弹出连接错误。

## 打包

```bash
pyinstaller tianyi.spec
```

生成的 `dist/洛天依` 目录需要整体保留，模型资源在 `assets/live2d` 中。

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
