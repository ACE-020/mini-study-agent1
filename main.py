from prompts import new_conversation
from llm import complete
# from config import load_config()
import os

messages=new_conversation()
# config=load_config()
config={
    "api_key":os.environ["LLM_API_KEY"],
    "base_url":"https://api.deepseek.com",
    "model":"deepseek-flash",
}

while True:
    user_text=input("你：")
    if user_text=='/exit':
        break
    elif user_text=='':
        print("消息不能为空！")
        continue
    else:
        messages.append({"role":"user","content":user_text})

    reply=complete(config,messages)
    messages.append({"role":"assistant","content":reply})

    print(messages)