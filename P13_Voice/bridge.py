"""USB 语音桥。默认在本机回放，只在明确传入 --chat 时访问模型服务。"""
import argparse
import getpass
import io
import json
import os
import secrets
import time
import urllib.error
import urllib.request
import wave
import serial

BAUD = 921600
BASE = os.getenv("AI_BASE_URL", "https://api.openai.com/v1").rstrip("/")


def wav_bytes(pcm):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        wav.writeframes(pcm)
    return buffer.getvalue()


def request(endpoint, token, body, kind="application/json"):
    if not BASE.startswith("https://"):
        raise ValueError("服务地址需要 HTTPS")
    if isinstance(body, dict):
        body = json.dumps(body).encode()
    req = urllib.request.Request(BASE + endpoint, data=body, headers={
        "Authorization": "Bearer " + token, "Content-Type": kind})
    with urllib.request.urlopen(req, timeout=40) as result:
        if endpoint == "/audio/speech":
            return result.read(1440001)
        return json.load(result)


def answer(pcm, token):
    boundary = secrets.token_hex(16)
    model = os.getenv("ASR_MODEL", "whisper-1")
    body = (f'--{boundary}\r\nContent-Disposition: form-data; name="model"\r\n\r\n{model}\r\n'
            f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="mic.wav"\r\n'
            'Content-Type: audio/wav\r\n\r\n').encode() + wav_bytes(pcm)
    body += f"\r\n--{boundary}--\r\n".encode()
    transcript = request("/audio/transcriptions", token, body,
                         "multipart/form-data; boundary=" + boundary)["text"]
    if not isinstance(transcript, str) or not transcript.strip():
        raise ValueError("没有听清，请再试一次")
    transcript = transcript.strip()
    print("你说", transcript)
    response = request("/chat/completions", token, {
        "model": os.getenv("CHAT_MODEL", "gpt-4o-mini"),
        "messages": [{"role": "system", "content": "请用不超过 55 个汉字直接回答，适合朗读。"},
                     {"role": "user", "content": transcript}]})
    content = response["choices"][0]["message"]["content"]
    if not isinstance(content, str) or not content.strip():
        raise ValueError("没有收到可朗读的回答，请再试一次")
    text = content.strip()[:100]
    print("回答", text)
    speech = request("/audio/speech", token, {
        "model": os.getenv("TTS_MODEL", "tts-1"), "input": text,
        "voice": "alloy", "response_format": "pcm"})
    if not speech or len(speech) % 2 or len(speech) > 1440000:
        raise ValueError("语音格式或长度超出限制")
    return speech


def play(port, pcm, rate):
    port.write(f"PLAY {len(pcm)} {rate}\n".encode("ascii"))
    for offset in range(0, len(pcm), 512):
        if port.readline().strip() != b"NEXT":
            raise IOError("没有收到板子的播放请求")
        port.write(pcm[offset:offset + 512])
    if port.readline().strip() != b"DONE":
        raise IOError("播放未完成")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("port")
    parser.add_argument("--chat", action="store_true")
    args = parser.parse_args()
    token = ""
    if args.chat:
        token = os.getenv("OPENAI_API_KEY") or getpass.getpass("API 密钥（隐藏输入） ")
        if not token:
            raise SystemExit("未提供 API 密钥")
    with serial.Serial(args.port, BAUD, timeout=7, write_timeout=3) as port:
        time.sleep(2)
        port.reset_input_buffer()
        port.write(b"RESET\n")
        print("对话模式" if token else "本地回放模式", "· 按 K1 开始")
        while True:
            line = port.readline().strip()
            if line == b"ERROR":
                print("请检查 I2S 接线和串口")
            if line != b"MIC 128000":
                continue
            try:
                print("录音中…")
                audio = port.read(128000)
                if len(audio) != 128000:
                    raise IOError("录音不完整")
                if token:
                    play(port, answer(audio, token), 24000)
                else:
                    play(port, audio, 16000)
                print("可再次按 K1")
            except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
                print("本次未完成", exc)
                port.reset_input_buffer()
                port.write(b"RESET\n")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
