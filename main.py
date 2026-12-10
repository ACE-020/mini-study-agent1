from prompts import new_conversation
from model import ask_model

messages=new_conversation()

while True:
    user_text=input("你：")
    if user_text=='/exit':
        break
    elif user_text=='':
        print("消息不能为空！")
        continue
    else:
        messages.append({"role":"user","content":user_text})

    reply=ask_model(messages)
    messages.append({"role":"assistant","content":reply})

    print(messages)