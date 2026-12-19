import json
from datetime import datetime

def save_conversation(messages):
    """
    在准备保存本轮对话时，调用此函数。
    
    输入：messages:list，形如[{"role":"assistant","content":"..."},{...}]
    输出：一份名为conversations.jsonl的文件，在.gitignore中。pr时不要把测试文件放进去。
    """
    record={
        "time":datetime.now().isoformat(timespec="seconds"),
        "messages":messages
    }
    #|离开代码块自动关闭文件     |追加写入模式           |文件对象命名为f
    with open("conversations.jsonl","a",encoding="utf-8") as f:
        f.write(json.dumps(record,ensure_ascii=False)+"\n") #f是文件对象，write是提供的方法，不主动换行
        #            ^python对象序列化并写入文件 ^中文直接显示
    #a:追加写入，w：覆盖写入，r：读取