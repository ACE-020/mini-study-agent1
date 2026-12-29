#include <Arduino.h>  // 引入 Arduino 核心
#include <lcdgfx.h>  // 引入 OLED 驱动库

DisplaySSD1325_128x64_SPI oled(14, {0, 10, 9, 8000000, 12, 11});  // 按指南引脚初始化屏幕
uint8_t frames[16][4096];  // 最多 16 帧 4bpp 缓存，共占 64 KB RAM
uint8_t FRAME = 0;  // 视频帧数，0 表示还没从串口收到
int got = 0;  // 已经收到的帧数
int current = 0;  // 当前播放的帧号
bool playing = false;  // false=接收中，true=循环播放中
const uint8_t BUTTON_PIN = 15;  // 按钮引脚：GPIO15（按钮另一端接 GND）
const unsigned long BUTTON_DEBOUNCE_MS = 50;  // 消抖时间：原始电平要连续 50 ms 不变才算数
bool buttonIsDown = false;  // 按钮已经确认的稳定状态：true=按下
bool buttonRawDown = false;  // 最近一次读到的原始电平对应的状态
unsigned long buttonRawChangeMs = 0;  // 原始电平最近一次变化的时刻

void checkButton() {  // 检测按钮，按下时只通过串口向电脑发一条消息，不影响播放
  bool rawDown = (digitalRead(BUTTON_PIN) == LOW);  // 内部上拉，按下时读到低电平
  if (rawDown != buttonRawDown) {  // 原始电平刚变化（可能是抖动），从现在起重新计时
    buttonRawDown = rawDown;  // 记录这次的原始电平
    buttonRawChangeMs = millis();  // 记录变化时刻
    return;  // 还没稳定，直接返回
  }  // 原始电平变化处理结束
  if (rawDown != buttonIsDown && millis() - buttonRawChangeMs >= BUTTON_DEBOUNCE_MS) {  // 新电平已连续保持 50 ms 不变
    buttonIsDown = rawDown;  // 确认稳定状态真的改变了
    if (buttonIsDown) {  // 只在“松开 -> 按下”这一下发送，松开和一直按住都不发
      Serial.println("BUTTON");  // 向电脑发送消息（可改成自己想要的内容）
    }  // 按下处理结束
  }  // 稳定状态判断结束
}  // checkButton 结束

void setup() {  // 上电初始化
  pinMode(BUTTON_PIN, INPUT_PULLUP);  // 打开内部上拉，按钮未按下时为高电平
  Serial.begin(921600);  // 串口 921600 8N1，与 Python 一致
  oled.begin();  // 初始化 OLED

  // lcdgfx 1.3.1 的 SSD1325 修正：显示开 + 上下方向
  auto &intf = oled.getInterface();  // 取 oled 的底层接口
  intf.commandStart();  // 开始发送命令
  intf.send(0xA0);  // 发送 SSD1325 命令 0xA0
  intf.send(0x43);  // 发送 SSD1325 命令 0x43
  intf.send(0xAF);  // 发送 SSD1325 命令 0xAF（打开显示）
  intf.stop();  // 结束本次传输
  delay(100);  // 等待屏幕稳定

  oled.clear();  // 清屏
}  // setup 结束

void loop() {  // 主循环
  checkButton();  // 每轮循环都检测一次按钮
  if (playing && Serial.available()) {  // 播放中收到任意字节
    Serial.read();  // 丢弃这个字节（Python 发来的 0x00 重置信号）
    got = 0;  // 接收计数清零
    current = 0;  // 播放帧号清零
    FRAME = 0;  // 帧数清零，重新等待帧数
    playing = false;  // 回到接收状态
    return;  // 结束本轮循环
  }  // 重置处理结束
  if (!playing) {  // 接收阶段
    if (FRAME == 0) {  // 还没收到视频帧数
      if (Serial.available()) {  // 串口有数据
        uint8_t n = Serial.read();  // 读出一个字节
        if (n >= 1 && n <= 16) FRAME = n;  // 1~16 才是合法帧数
      }  // 帧数读取结束
      return;  // 继续等待帧数
    }  // 帧数判断结束
    if (Serial.available() && Serial.read() == 0xA5) {  // 读到帧头第 1 字节 0xA5
      while (!Serial.available()) {}  // 等待帧头第 2 字节
      if (Serial.read() == 0x5A) {  // 帧头第 2 字节是 0x5A
        Serial.readBytes(frames[got], 4096);  // 读入一帧 4096 字节 4bpp 数据
        got++;  // 已收帧数加一
        if (got == FRAME) {  // FRAME 帧全部到齐
          playing = true;  // 进入播放状态
          current = 0;  // 从第 0 帧开始播放
        }  // 收满判断结束
      }  // 帧头判断结束
    }  // 接收判断结束
    return;  // 继续等待下一帧
  }  // 接收阶段结束
  oled.drawBitmap4(0, 0, 128, 64, frames[current]);  // 显示当前帧
  current = (current + 1) % FRAME;  // 指向下一帧，播完最后一帧回到第 0 帧
  unsigned long frameStart = millis();  // 记录这一帧开始显示的时刻
  while (millis() - frameStart < 125) {  // 等待 125 ms（8 fps），等待期间也检测按钮
    checkButton();  // 播放中按下按钮也能及时发出消息
  }  // 帧间隔等待结束
}  // loop 结束
