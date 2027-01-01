#ifndef SCREEN_BUTTON_H  // 防止重复包含
#define SCREEN_BUTTON_H

#include <Arduino.h>  // 提供 uint8_t、uint16_t、LOW、HIGH 等类型和常量

struct ButtonConfig {  // 描述一个按键
  uint8_t pin;  // 按键连接的 GPIO 编号
  uint8_t activeLevel;  // 按下时的电平：LOW 表示按下接地，HIGH 表示按下接高电平
  uint16_t debounceMs;  // 消抖时间（毫秒）：电平稳定这么久才确认状态变化
  const char* signal;  // 确认按下后通过串口发送的信号名，也是 Python 端收到的字节串
};

// 按键配置表：增减按键或修改引脚、电平、消抖时间、串口信号都只需要改这里
static const ButtonConfig BUTTONS[] = {
    {15, LOW, 50, "BUTTON"},  // GPIO15：原按钮，按下接 GND，发送 BUTTON
    {4, LOW, 50, "NEXT"},  // GPIO4：新按钮，按下接 GND，发送 NEXT
    {5, LOW, 50, "PREV"},  // GPIO5：新按钮，按下接 GND，发送 PREV
};

constexpr size_t BUTTON_COUNT = sizeof(BUTTONS) / sizeof(BUTTONS[0]);  // 配置表里的按键总数

#endif  // SCREEN_BUTTON_H 结束
