#include <Arduino.h>
#include <ESP_I2S.h>

constexpr int BUTTON = 32, BCLK_PIN = 26, WS_PIN = 25;
constexpr int MIC_DATA = 34, AMP_DATA = 22;
constexpr uint32_t BAUD = 921600;
constexpr size_t CHUNK = 512;
constexpr int FRAMES = 64000;  // 每次录制 4 秒
constexpr int GAIN_SHIFT = 14; // INMP441 高 24 位，适度增益
I2SClass audio;
bool waiting = false;
uint32_t sentAt = 0;

bool capture() {
  audio.setPins(BCLK_PIN, WS_PIN, -1, MIC_DATA);
  if (!audio.begin(I2S_MODE_STD, 16000, I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_STEREO)) return false;
  int32_t input[256];
  int16_t mono[128];
  // 先等麦克风时钟稳定，丢掉刚开始的 80 ms。
  for (int block = 0; block < 10; ++block) {
    if (audio.readBytes((char *)input,sizeof(input)) != sizeof(input)) {
      audio.end();
      return false;
    }
  }
  Serial.printf("MIC %u\n", unsigned(FRAMES * 2));
  for (int n = 0; n < FRAMES; n += 128) {
    if (audio.readBytes((char *)input,sizeof(input)) != sizeof(input)) {
      audio.end();
      return false;
    }
    for (int i = 0; i < 128; ++i) {
      int32_t sample = input[2*i] >> GAIN_SHIFT;
      mono[i] = constrain(sample,-32768,32767);
    }
    Serial.write((uint8_t *)mono,sizeof(mono));
  }
  audio.end();
  return true;
}

bool playback(uint32_t bytes, int rate) {
  if (!bytes || bytes % 2 || bytes > 1440000 || (rate != 16000 && rate != 24000)) return false;
  audio.setPins(BCLK_PIN, WS_PIN, AMP_DATA, -1);
  if (!audio.begin(I2S_MODE_STD, rate, I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_STEREO)) return false;
  int16_t mono[CHUNK/2], stereo[CHUNK];
  bool ok = true;
  while (bytes) {
    size_t length = bytes > CHUNK ? CHUNK : bytes;
    Serial.println("NEXT");
    if (Serial.readBytes((char *)mono, length) != length) { ok = false; break; }
    for (size_t i = 0; i < length/2; ++i) {
      stereo[2*i] = stereo[2*i+1] = mono[i]/4;
    }
    if (audio.write((const uint8_t *)stereo, length*2) != length*2) { ok = false; break; }
    bytes -= length;
  }
  delay(180);
  audio.end();
  return ok;
}

void setup() {
  Serial.setRxBufferSize(4096);
  Serial.begin(BAUD);
  Serial.setTimeout(3500);
  pinMode(BUTTON, INPUT_PULLUP);
  pinMode(AMP_DATA, OUTPUT);
  digitalWrite(AMP_DATA, LOW);
  Serial.println("READY");
}

void loop() {
  static bool held = false;
  if (Serial.available()) {
    String line = Serial.readStringUntil('\n');
    line.trim();
    unsigned long bytes = 0;
    int rate = 0;
    if (line == "RESET") {
      waiting = false;
      Serial.println("READY");
    } else if (waiting && sscanf(line.c_str(),"PLAY %lu %d",&bytes,&rate)==2) {
      bool ok = playback(bytes,rate);
      waiting = false;
      pinMode(AMP_DATA, OUTPUT);
      digitalWrite(AMP_DATA, LOW);
      Serial.println(ok ? "DONE" : "ERROR");
    }
  }
  if (waiting && millis()-sentAt > 180000) waiting = false;
  if (digitalRead(BUTTON)) held = false;
  else if (!held && !waiting) {
    delay(24);
    if (!digitalRead(BUTTON)) {
      held = true;
      waiting = capture();
      sentAt = millis();
      if (!waiting) Serial.println("ERROR");
    }
  }
  delay(3);
}
