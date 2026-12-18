from prompts import new_conversation
from llm import complete
from config import load_config,ConfigError
import os
from conversation_log import save_conversation

messages=new_conversation()
try:
    config=load_config()
except ConfigError as error: #给ConfigError返回的文字取名为error，并在下面打出来，以得到确定的错误原因
    raise SystemExit(str(error)) #打印报错后直接退出，不执行下面的

while True:
    user_text=input("你：")
    if user_text=='/exit':
        save_conversation(messages)
        break
    elif user_text=='':
        print("消息不能为空！")
        continue
    else:
        messages.append({"role":"user","content":user_text})

    reply=complete(config,messages)
    messages.append({"role":"assistant","content":reply})

    print(reply)