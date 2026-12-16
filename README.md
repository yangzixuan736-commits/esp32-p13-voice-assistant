# ESP32 按键语音助手 · P13

按一次 K1 录 4 秒，电脑端识别语音、生成中文回答并合成语音，ESP32 用扬声器播放。录音经 USB 流式传送，适配无 PSRAM 的经典 ESP32。默认运行本地回放，无需账号。对话模式需要电脑联网及可用的语音、文本模型 API 额度。

> 按键录音 → I²S 采样 → USB 传给电脑 → 分块回传 → 扬声器播放

[主程序](P13_Voice/P13_Voice.ino) · [完整工程](P13_Voice/) · [PlatformIO 配置](P13_Voice/platformio.ini) · [编译方式](#编译方式)

## 工作原理

1. **把声音变成数字**　按下 K1 后，`capture()` 通过 I²S 读取麦克风，先丢弃约 80 毫秒的数据，等时钟稳定。麦克风选用左声道，程序从交替排列的左右声道中取出 `input[2*i]`，再将每个采样值缩放并限制在 16 位有符号整数范围内。
2. **边录边交给电脑**　每秒采集 16,000 个样本，录制 4 秒，每个样本占 2 字节，合计 128,000 字节。板子先发出 `MIC 128000`，随后每次发送 128 个样本，节省板载内存。电脑上的 `bridge.py` 默认原样回传录音，只有启用 `--chat` 才会将录音交给在线服务转写，再生成回答并合成语音。
3. **让播放端决定传输节奏**　`playback()` 每发一次 `NEXT`，电脑就发送最多 512 字节。板子把单声道样本的幅度缩至约四分之一，再复制到左右声道送往功放。分块请求可以避免电脑一次发送过多数据。

**动手验证**　选择本地回放，让扬声器远离耳朵。按键后隔半秒轻敲桌面两次，停一秒再敲一次。回放时应听到相同的节奏，电脑随后提示“可再次按 K1”。

## 接线

- INMP441 的 VDD 接 3.3 V，GND 与 L/R 接地，SD 接 GPIO34，SCK 接 26，WS 接 25。使用左声道。
- MAX98357A 的 BCLK 接 26、LRC 接 25、DIN 接 22，输入按模块要求供电，使用共地的低压独立供电。扬声器接功放两输出端。3.3 V 逻辑线和功放电源分开。高阻态时可用 10 kΩ 电阻将 DIN 下拉。
- K1 接 GPIO32 和地。与底板按键共用的 25、26 须断开原模块，建议单用核心板。

## 快速试音

1. 上传固件，关闭串口监视器。在项目目录用 PowerShell 执行 `python -m pip install -r requirements.txt` 和 `python -m serial.tools.list_ports`。
2. 运行 `python bridge.py COM16`，按实际端口替换 COM16。等电脑提示后，按一下 K1，稍等约 0.2 秒说话。4 秒结束后应听到自己的声音。过载时把 GAIN_SHIFT 从 14 改为 16。串口异常请换短数据线，或将两端 BAUD 同时改成 460800（此时改用 16 kHz 试音）。
3. 对话模式使用 `python bridge.py COM16 --chat`，按提示在电脑端隐藏输入 API 密钥，也可从环境变量 OPENAI_API_KEY 读取。密钥只在电脑进程内使用。一次按键会把 4 秒录音发送给转写服务，再将文本发往回答和语音合成服务，按服务商标准计费。合成声音由 AI 生成。按 Ctrl+C 退出。

默认使用 OpenAI API。兼容服务可用环境变量 AI_BASE_URL 设置可信 HTTPS 服务的 /v1 路径，模型用 ASR_MODEL、CHAT_MODEL、TTS_MODEL 覆盖。接口需支持 audio/transcriptions、chat/completions、audio/speech 的 24 kHz 单声道小端 PCM。首次调试先测回放，再检查网络、服务可用性和额度。

## 编译方式

下载仓库并解压，保留 [P13_Voice](P13_Voice/) 目录名和内部结构。本文中的工程目录均指这个子目录。

配套文件　[bridge.py](P13_Voice/bridge.py) · [requirements.txt](P13_Voice/requirements.txt)

- **Arduino IDE**　在开发板管理器安装 Espressif 的 esp32 4.0.0，打开 [P13_Voice.ino](P13_Voice/P13_Voice.ino)，选择 ESP32 Dev Module、4 MB Flash 和 Huge APP 分区，点击“验证”。
- **PlatformIO**　在 VS Code 单独打开含有 [platformio.ini](P13_Voice/platformio.ini) 的工程目录并点击 Build，或在该目录执行 `pio run`。[pio/main.cpp](P13_Voice/pio/main.cpp) 引入同一份主程序。
- **串口**　选择本次识别的 USB 串口，波特率为 921600。同一时刻只允许一个程序占用串口。

在线问答会将语音发送到所选服务，首次试音请使用本地回放。个人配置只在本机填写，提交代码前请移除真实凭据。

本项目已按经典 ESP32-WROOM-32 的目标配置完成编译检查，尚未在具体底板上完整实测。烧录会替换当前应用。接线前请断电，按实物确认引脚和驱动型号，ESP32 的 GPIO 使用 3.3 V 逻辑。
