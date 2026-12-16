from flask import Flask,request
from question_bank import save_question,list_questions
from prompts import new_conversation
from llm import complete
from config import load_config,ConfigError

app=Flask(__name__)

@app.get("/")
def index():
    print("start!")
    return "Hello World!"

@app.get("/api/questions")
def list_mistakes():
    return list_questions()

@app.post("/api/questions")
def save_mistake():
    data=request.get_json()
    return {"id":save_question(data["content"])}

@app.post("/api/chat")
def chat():
    data=request.get_json()
    messages=new_conversation()+data["messages"]
    print(messages)
    return {"reply":"this is a monihuifu:)"}

if __name__=="__main__":
    app.run(host="127.0.0.1",port=8000)