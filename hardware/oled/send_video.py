def _make_text_overlay(text, W, H, font_size=12, x=2, y=2, w=64, h=24):  # 生成叠加在视频帧上的文字图层
    """把文字渲染到 (x, y) 处、宽 w 高 h 的文本框图层；text 为空时返回 None。"""  # 函数说明
    import os  # 导入系统路径模块，用来查找字体文件
    from PIL import Image, ImageDraw, ImageFont  # 导入 Pillow 图像库，用来画字

    text = str(text).strip()  # 空文本不画文本框
    if not text:  # 没有文字就直接返回
        return None  # 没有文字时不需要文本框
    font_size, x, y, w, h = int(font_size), int(x), int(y), int(w), int(h)  # 统一转成整数像素
    assert font_size > 0, "字号必须大于 0"  # 字号不能是 0 或负数
    assert w >= 9 and h >= 9, "文本框太小，宽高至少为 9 像素"  # 要留得下 1 像素边框和 3 像素内边距
    assert x >= 0 and y >= 0 and x + w <= W and y + h <= H, f"文本框超出屏幕：屏幕 {W}x{H}，文本框 x={x}, y={y}, w={w}, h={h}"  # 文本框必须在屏幕内

    FONT_FILES = (  # 优先使用带中文字形的字体
        r"C:\Windows\Fonts\msyh.ttc",  # 微软雅黑
        r"C:\Windows\Fonts\simhei.ttf",  # 黑体
        r"C:\Windows\Fonts\simsun.ttc",  # 宋体
        r"C:\Windows\Fonts\Deng.ttf",  # 等线
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",  # Linux Noto
        "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",  # Linux 文泉驿
        "/System/Library/Fonts/PingFang.ttc",  # macOS 苹方
    )  # 字体候选列表结束
    font_file = next((f for f in FONT_FILES if os.path.exists(f)), None)  # 找到第一个可用字体
    font = ImageFont.truetype(font_file, font_size) if font_file else ImageFont.load_default(font_size)  # 按指定字号加载字体
    border, pad, spacing = 1, 3, 2  # 边框粗细、文字内边距、行间距
    inner_w, inner_h = w - 2 * (border + pad), h - 2 * (border + pad)  # 文本框内部可显示文字的区域大小

    probe = ImageDraw.Draw(Image.new("L", (1, 1)))  # 只用来测量文字尺寸
    left, top, _, _ = probe.multiline_textbbox((0, 0), text, font=font, spacing=spacing)  # 文字实际占用的左上偏移
    text_layer = Image.new("RGBA", (inner_w, inner_h), (0, 0, 0, 0))  # 文字图层，大小就是内部区域，放不下的文字会被裁掉
    ImageDraw.Draw(text_layer).multiline_text((-left, -top), text, font=font, fill=(255, 255, 255, 255), spacing=spacing)  # 白色文字，支持 \n 换行

    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))  # 固定宽高的文本框底图
    draw = ImageDraw.Draw(overlay)  # 在底图上画文本框
    draw.rounded_rectangle((0, 0, w - 1, h - 1), radius=2, fill=(0, 0, 0, 190), outline=(255, 255, 255, 255), width=border)  # 半透明黑底 + 白色圆角边框
    overlay.alpha_composite(text_layer, (border + pad, border + pad))  # 把文字放进边框以内，不压住边框
    gray = overlay.convert("RGB").convert("L")  # 取灰度颜色（黑底白字）
    alpha = overlay.getchannel("A")  # 取透明度，用来和视频画面混合
    return gray, alpha, x, y  # 返回叠加层和它在屏幕上的位置


def _paste_text_overlay(frame, W, H, overlay):  # 把文字图层合成到一帧灰度画面上
    """把文本框叠加到一帧 W×H 的灰度数据上，返回新的灰度字节。"""  # 函数说明
    from PIL import Image  # 导入 Pillow 图像库

    gray, alpha, x, y = overlay  # 拆出叠加层、透明度和左上角位置
    img = Image.frombytes("L", (W, H), frame)  # 把这一帧的灰度字节转成图像
    img.paste(gray, (x, y), alpha)  # 按透明度把文本框贴到 (x, y) 位置
    return img.tobytes()  # 转回灰度字节


ESP_VIDS = (0x303A, 0x10C4, 0x1A86, 0x0403, 0x067B)  # Espressif、CP210x、CH340、FTDI、PL2303 的 USB VID


def find_serial_port():  # 自动查找板子所在的串口
    """自动找到 ESP32 所在的串口，返回 pyserial 的串口信息对象（ESP32 原生 USB 优先）。"""  # 函数说明
    from serial.tools import list_ports  # 导入串口枚举工具

    ports = [p for p in list_ports.comports() if p.vid in ESP_VIDS or "USB" in ((p.description or "") + (p.hwid or "")).upper()]  # 只保留常见 ESP32 的 USB 串口
    ports = [p for p in ports if "BTH" not in (p.hwid or "").upper() and "BLUETOOTH" not in (p.description or "").upper()]  # 排除蓝牙串口
    assert ports, "没有找到 ESP32 串口，请检查 USB 线和驱动"  # 找不到串口就报错
    ports.sort(key=lambda p: (p.vid != 0x303A, p.vid not in ESP_VIDS))  # ESP32 原生 USB 优先，其次其它常见 USB 串口芯片
    return ports[0]  # 返回第一个候选串口


def handle_button_event(port, on_signal):  # port 是串口对象，on_signal 是收到一个信号时要调用的函数
    """逐个处理本次读到的全部完整信号，返回处理个数；on_signal 接收信号字节串。"""  # 每个信号单独交给回调处理
    received = getattr(port, "_button_rx", b"")  # 取出上次没凑成整行的残留数据
    waiting = port.in_waiting  # 接收缓冲区里当前有多少字节
    if waiting:  # 只有缓冲区里有数据才读取，避免阻塞
        received += port.read(waiting)  # 一次读走缓冲区里的全部消息并拼到残留数据后面
    *lines, port._button_rx = received.split(b"\n")  # 最后一段可能还没收完，留到下次
    count = 0  # 记录本次处理的完整信号数
    for signal in map(bytes.strip, lines):  # 去掉每行首尾的空白和回车符，逐个查看完整消息
        if signal:  # 跳过空行
            on_signal(signal)  # 把当前信号交给回调，由回调决定它对应的动作
            count += 1  # 已处理的信号数加一
    return count  # 返回本次处理的信号总数


def send_video(path, text="", font_size=9, x=2, y=12, w=42, h=16, port=None):  # 把视频发到 OLED 屏幕播放
    """发送视频到屏幕。font_size 是字号（像素），(x, y) 是文本框左上角，w×h 是文本框宽高。

    port: 已经打开的串口对象；传入时直接复用它（不重新打开、不关闭），None 时自己找串口打开。
    """
    import subprocess  # 导入子进程模块，用来调用 ffmpeg
    import time  # 导入时间模块，用来等待串口和板子
    import serial  # 导入 pyserial 串口库（pip install pyserial）

    VIDEO = path  # 输入视频
    TEXT = text  # 左上角文本框里显示的文字，可用 \n 换行；为空字符串时不显示文本框
    W, H, BATCH = 128, 64, 16  # 宽 128、高 64、每批最多 16 帧

    raw = subprocess.check_output([  # 调用 ffmpeg 解码出所有灰度帧
        "ffmpeg", "-v", "error", "-i", VIDEO,  # 输入视频
        "-vf", f"scale={W}:{H}:flags=area,format=gray",  # 缩放到 128×64 并转成灰度
        "-f", "rawvideo", "-pix_fmt", "gray", "-",  # 输出原始灰度帧
    ])  # ffmpeg 命令结束
    assert len(raw) % (W * H) == 0, "每帧必须完整"  # 每帧字节数必须对齐
    N = len(raw) // (W * H)  # 视频总帧数
    assert N >= 1, "视频至少要有 1 帧"  # 至少要有一帧
    overlay = _make_text_overlay(TEXT, W, H, font_size, x, y, w, h)  # 只生成一次文本框，后面每帧复用

    own_port = port is None  # True 表示串口是本次函数自己打开的，结束时也要由它关闭
    if own_port:  # 没传串口才自己找并打开
        info = find_serial_port()  # 自动找到 ESP32 串口
        PORT = info.device  # 串口设备名
        print("自动选择串口:", PORT, info.description)  # 打印自动选中的串口
        port = serial.Serial(PORT, 921600, write_timeout=3)  # 打开串口，波特率 921600（8N1）；写入超过 3 秒就报错，避免一直卡住
        time.sleep(2)  # 等待 ESP32 上电/复位启动完成

    for start in range(0, N, BATCH):  # 每批最多 BATCH 帧
        batch = raw[start * W * H:min(N, start + BATCH) * W * H]  # 取出本批灰度数据
        count = len(batch) // (W * H)  # 本批帧数（最后一批可能不足 16 帧）
        port.write(b"\x00")  # 发送重置字节，让正在播放的板子回到接收状态
        time.sleep(0.3)  # 等待板子处理重置
        port.write(bytes([count]))  # 先发送本批帧数
        time.sleep(0.1)  # 等待板子接收帧数
        for i in range(count):  # 逐帧发送本批的每一帧
            g = batch[i * W * H:(i + 1) * W * H]  # 取出本帧的 8192 个灰度值
            if overlay is not None:  # 传了 text 才叠加文本框
                g = _paste_text_overlay(g, W, H, overlay)  # 把文本框画到本帧的 (x, y) 位置
            n = bytes((v * 15 + 127) // 255 for v in g)  # 8 位灰度取最近的 0..15 级
            bpp = bytes(n[j] | (n[j + 1] << 4) for j in range(0, W * H, 2))  # 每两个像素拼成一个字节
            port.write(b"\xA5\x5A" + bpp)  # 发送 2 字节帧头 + 4096 字节 4bpp 数据
        port.flush()  # 等本批最后一帧发完
        time.sleep(count * 0.125 + 0.2)  # 等本批播放完，再发下一批

    if own_port:  # 只关闭自己打开的串口，外部传入的由调用者关闭
        port.close()  # 关闭串口，最后一批会留在板子里继续循环


def screen_off():  # 让屏幕不再显示：发送 1 帧全黑画面
    import time  # 导入时间模块，用来等待串口和板子
    import serial  # 导入 pyserial 串口库
    info = find_serial_port()  # 自动找到 ESP32 串口
    port = serial.Serial(info.device, 921600)  # 打开自动选中的串口，波特率 921600（8N1）
    time.sleep(2)  # 等待 ESP32 上电/复位启动完成
    port.write(b"\x00")  # 发送重置字节，让正在播放的板子回到接收状态
    time.sleep(0.3)  # 等待板子处理重置
    port.write(b"\x01")  # 先发送本批帧数：1 帧
    time.sleep(0.1)  # 等待板子接收帧数
    port.write(b"\xA5\x5A" + bytes(4096))  # 发送帧头 + 1 帧 4096 字节全 0 的 4bpp 黑屏数据
    port.flush()  # 等黑屏帧真正发完
    port.close()  # 关闭串口，屏幕保持全黑、不再播放动画


if __name__ == "__main__":  # 直接运行本文件时才执行，被 import 时不会动串口
    import time  # 导入时间模块，用来等待和循环延时
    import serial  # 导入 pyserial 串口库
    import sys  # 导入命令行参数模块，可在运行时指定视频文件
    from pathlib import Path  # 用来按脚本所在目录定位默认视频

    VIDEO = sys.argv[1] if len(sys.argv) > 1 else str(Path(__file__).resolve().parent / "video_example" / "campfire_128x64_preview_4x.mp4")  # 命令行优先，默认用脚本旁边的示例视频，不再写死绝对路径

    a=0  # 经验值计数器，每按一次按钮加一
    info = find_serial_port()  # 自己确定板子在哪个串口
    print("自动选择串口:", info.device, info.description)  # 打印自动选中的串口
    button_port = serial.Serial(info.device, 921600, write_timeout=3)  # 打开串口，波特率 921600（8N1），与板子一致
    time.sleep(2)  # 等待 ESP32 上电/复位启动完成
    send_video(VIDEO, "经验"+str(a), port=button_port)  # 复用同一个串口先播放一次初始视频
    #screen_off()

    def on_signal(signal):  # handle_button_event 每收到一个信号就调用这个函数，按信号分发动作
        global a  # 要修改下面主程序里的计数器 a
        if signal == b"BUTTON":  # 目前只有 BUTTON 信号定义了动作
            print("按钮被按下")
            a += 1  # 经验值加一
            send_video(VIDEO, "经验"+str(a), port=button_port)  # 发送带最新经验值文字的视频，并复用已打开的串口

    try:  # 保证退出时关闭串口
        while True:  # 主循环：不断检查按钮事件
            handle_button_event(button_port, on_signal)  # 读取串口里本次到达的全部信号并逐个分发
            time.sleep(0.01)  # 休眠 10 ms，避免空转占满 CPU
    except KeyboardInterrupt:  # 按 Ctrl+C 结束主循环
        print("已停止监听按钮")  # 提示用户程序已经正常停止
    finally:  # 不管正常退出还是按 Ctrl+C，都要关闭串口
        button_port.close()  # 关闭串口，释放给其它程序使用
