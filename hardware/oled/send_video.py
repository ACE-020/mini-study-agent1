def _make_text_overlay(text, W, H, font_size=12, x=2, y=2, w=64, h=24):
    """把文字渲染到 (x, y) 处、宽 w 高 h 的文本框图层；text 为空时返回 None。"""
    import os  # 导入系统路径模块，用来查找字体文件
    from PIL import Image, ImageDraw, ImageFont  # 导入 Pillow 图像库，用来画字

    text = str(text).strip()  # 空文本不画文本框
    if not text:  # 没有文字就直接返回
        return None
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
    )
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


def _paste_text_overlay(frame, W, H, overlay):
    """把文本框叠加到一帧 W×H 的灰度数据上，返回新的灰度字节。"""
    from PIL import Image  # 导入 Pillow 图像库

    gray, alpha, x, y = overlay  # 拆出叠加层、透明度和左上角位置
    img = Image.frombytes("L", (W, H), frame)  # 把这一帧的灰度字节转成图像
    img.paste(gray, (x, y), alpha)  # 按透明度把文本框贴到 (x, y) 位置
    return img.tobytes()  # 转回灰度字节


ESP_VIDS = (0x303A, 0x10C4, 0x1A86, 0x0403, 0x067B)  # Espressif、CP210x、CH340、FTDI、PL2303 的 USB VID


def find_serial_port():
    """自动找到 ESP32 所在的串口，返回 pyserial 的串口信息对象（ESP32 原生 USB 优先）。"""
    from serial.tools import list_ports  # 导入串口枚举工具

    ports = [p for p in list_ports.comports() if p.vid in ESP_VIDS or "USB" in ((p.description or "") + (p.hwid or "")).upper()]  # 只保留常见 ESP32 的 USB 串口
    ports = [p for p in ports if "BTH" not in (p.hwid or "").upper() and "BLUETOOTH" not in (p.description or "").upper()]  # 排除蓝牙串口
    assert ports, "没有找到 ESP32 串口，请检查 USB 线和驱动"  # 找不到串口就报错
    ports.sort(key=lambda p: (p.vid != 0x303A, p.vid not in ESP_VIDS))  # ESP32 原生 USB 优先，其次其它常见 USB 串口芯片
    return ports[0]  # 返回第一个候选串口


def handle_button_event(port,button_code, on_press=None):
    """检查一次串口里有多少个按钮事件，每个都调用一次 on_press 响应；不等待，由主循环反复调用。

    port: 已经打开的 serial.Serial 对象
    button_code：板子按下按钮时发来的消息，与 screen.ino 里的 Serial.println("BUTTON") 对应
    on_press: 收到按钮事件后执行的无参函数；None 时用默认响应（打印一条提示）
    返回本次收到并响应的按钮事件个数（0 表示没有按钮事件）
    """
    if on_press is None:  # 没传响应函数就用默认的：打印提示
        def on_press():  # 定义默认响应函数
            print("按钮被按下")  # 在电脑终端打印提示

    received = getattr(port, "_button_rx", b"")  # 取出上次没凑成整行的残留数据
    waiting = port.in_waiting  # 接收缓冲区里当前有多少字节
    if waiting:  # 有数据就立刻读出来（没有数据时不读，避免阻塞）
        received += port.read(waiting)  # 读走缓冲区里的全部数据并追加到缓存
    lines = received.split(b"\n")  # 按换行符拆分，最后一段可能还不完整
    port._button_rx = lines.pop()  # 把不完整的最后一段留到下次调用再拼
    count = 0  # 本次检查到的按钮事件数
    for line in lines:  # 逐个检查已经完整的行
        if line.strip() == button_code:  # 这一行正是板子发来的按钮消息
            count += 1  # 按钮事件数加一
    for _ in range(count):  # 每个按钮事件调用一次响应函数
        on_press()  # 调用响应函数
    return count  # 返回按钮事件个数，0 表示没有


def send_video(path, text="", font_size=9, x=2, y=12, w=42, h=16, port=None):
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

    a=0
    send_video(r"C:\Users\HHS\Desktop\oled\video_example\campfire_128x64_preview_4x.mp4","经验"+str(a))
    #screen_off()

    info = find_serial_port()  # 自己确定板子在哪个串口
    print("自动选择串口:", info.device, info.description)  # 打印自动选中的串口
    button_port = serial.Serial(info.device, 921600, write_timeout=3)  # 打开串口，波特率 921600（8N1），与板子一致
    time.sleep(2)  # 等待 ESP32 上电/复位启动完成
    try:  # 保证退出时关闭串口
        while True:  # 主循环：不断检查按钮事件
            button_count=handle_button_event(button_port,b'BUTTON')  # 本次读到的按钮事件个数
            for _ in range(button_count):  # 每按一次响应一次，发送视频期间排队的按键也会依次处理
                a+=1
                send_video(r"C:\Users\HHS\Desktop\oled\video_example\campfire_128x64_preview_4x.mp4","经验"+str(a), port=button_port)  # 复用已打开的 button_port，不能再打开一次同一个串口
            time.sleep(0.01)  # 休眠 10 ms，避免空转占满 CPU
    except KeyboardInterrupt:  # 按 Ctrl+C 结束主循环
        print("已停止监听按钮")
    finally:
        button_port.close()  # 关闭串口，释放给其它程序使用
