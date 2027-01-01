"""监听串口，把每个完整的按键信号连同时间写入 CSV，用于真实按键测试。"""

import argparse  # 解析命令行参数
import csv  # 把实测结果保存为 CSV
import sys  # 把项目根目录加入模块搜索路径
import time  # 计算经过时间和控制轮询间隔
from datetime import datetime  # 记录每个信号实际到达的本地时间
from pathlib import Path  # 处理路径和自动创建日志目录

import serial  # 打开串口（pip install pyserial）

ROOT = Path(__file__).resolve().parent.parent  # 项目根目录：tools 的上一级
sys.path.insert(0, str(ROOT))  # 允许直接导入项目根目录里的 send_video.py

from send_video import find_serial_port  # 复用项目的串口自动选择逻辑


def main():  # 程序入口
    parser = argparse.ArgumentParser(description="记录真实按键通过串口发出的信号")  # 创建参数解析器
    parser.add_argument("--port", help="串口名，例如 COM7；不传则自动选择")  # 可选串口名
    parser.add_argument("--seconds", type=float, default=60, help="监听多少秒，默认 60")  # 监听时长
    parser.add_argument("--output", type=Path, help="CSV 输出路径；不传则写入 docs/logs")  # 可选输出路径
    args = parser.parse_args()  # 读取命令行参数

    port_name = args.port or find_serial_port().device  # 优先用指定的串口，否则自动选择
    if args.output is None:  # 没有指定输出文件时自动命名，避免覆盖旧记录
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")  # 用当前时间生成文件名
        args.output = ROOT / "docs" / "logs" / f"button_serial_{stamp}.csv"  # 默认放到 docs/logs
    args.output.parent.mkdir(parents=True, exist_ok=True)  # 自动创建日志目录

    port = serial.Serial(port_name, 921600, timeout=0)  # 以 921600 8N1 打开，读取不阻塞
    try:  # 保证退出时关闭串口
        time.sleep(2)  # 打开串口会复位板子，等它启动完成
        port.reset_input_buffer()  # 丢弃启动阶段可能出现的无关数据
        start = time.monotonic()  # 记录监听开始时刻
        received = bytearray()  # 缓存暂时没拼成整行的字节
        counts = {}  # 统计每个信号出现的次数
        print(f"正在监听 {port_name}，时长 {args.seconds:g} 秒……", flush=True)  # 立即显示开始提示
        print(f"日志文件：{args.output}", flush=True)  # 显示 CSV 路径

        with args.output.open("w", encoding="utf-8-sig", newline="") as f:  # 新建 UTF-8 CSV 文件
            writer = csv.writer(f)  # 创建 CSV 写入器
            writer.writerow(["本地时间", "经过秒数", "信号", "原始字节(HEX)"])  # 写入表头
            while time.monotonic() - start < args.seconds:  # 在指定时长内持续轮询
                waiting = port.in_waiting  # 当前串口接收缓冲区里的字节数
                if waiting:  # 有数据就一次读完，不等待
                    received.extend(port.read(waiting))  # 把新数据接到未完成的行后面
                    while True:  # 一行里可能包含多个连续到达的信号，要全部拆出来
                        end = received.find(b"\n")  # 找第一个换行符
                        if end < 0:  # 没找到完整行，剩余部分留到下一轮
                            break  # 退出拆行循环
                        raw = bytes(received[:end + 1])  # 取出含换行符的完整原始字节
                        del received[:end + 1]  # 从缓存里移除已经处理的这一行
                        now = datetime.now().astimezone()  # 取当前带时区的本地时间
                        elapsed = time.monotonic() - start  # 计算相对开始经过的秒数
                        signal = raw.strip().decode("ascii", errors="replace")  # 去掉空白并转成信号名
                        writer.writerow([now.isoformat(timespec="milliseconds"), f"{elapsed:.3f}", signal, raw.hex(" ")])  # 保存一条实测记录
                        f.flush()  # 立即写盘，中途退出也不丢记录
                        counts[signal] = counts.get(signal, 0) + 1  # 对应信号计数加一
                        print(f"{now.isoformat(timespec='milliseconds')}  +{elapsed:7.3f}s  {signal}  [{raw.hex(' ')}]", flush=True)  # 同时打印到终端
                time.sleep(0.005)  # 休眠 5 ms，避免空转占满 CPU

        print("统计：" + "，".join(f"{key}×{value}" for key, value in counts.items()), flush=True)  # 输出每个信号的总数
        if received:  # 结束时若还有没换行的残留字节，也明确提示
            print(f"未组成完整行的残留字节：{bytes(received)!r}", flush=True)  # 便于发现异常分包
    finally:  # 不论正常结束还是 Ctrl+C 都关闭串口
        port.close()  # 释放串口给其它程序


if __name__ == "__main__":  # 直接运行脚本时才执行
    main()  # 开始监听
