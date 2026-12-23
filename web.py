from flask import Flask,request,render_template
from question_bank import save_question,list_questions,QuestionNotFoundError
from config import ConfigError
from study import run_turn

app=Flask(__name__)

@app.get("/")
def index():
    "进入主界面"
    return render_template("chat.html")

@app.get("/api/questions")
def list_mistakes():
    """
    列出全部题目。
    
    请求方法：GET
    请求路径：/api/questions
        
    返回值：
    list，形如 [{"id": 1, "content": "..."}, {"id": 2, "content": "..."}]；
    一道题也没有时返回 []。
    
    id是题库生成的题目编号
    content是完整题目原文。
    """
    return list_questions()

@app.post("/api/questions")
def save_mistake():
    """
    保存一条消息至题库。

    请求方法：POST
    请求路径：/api/questions

    请求体：
        {"content": "求 x² 的导数"}

    返回值：
        {"id": 1}

    content 为用户选中的完整消息原文。
    id 为题库生成的题目编号。
    """
    data=request.get_json()
    return {"id":save_question(data["content"])}

@app.post("/api/chat")
def chat():
    """
    接收对话历史及本轮用户消息，调用模型并返回回复。

    请求方法：POST
    请求路径：/api/chat

    请求体：
        {
            "messages": [
                {"role": "user", "content": "求x²的导数"},
                {"role": "assistant", "content": "2x"},
                {"role": "user", "content": "再出一道类似的题"}
            ]
        }

    返回值：
        {"reply": "请尝试求x³的导数。"}

    messages 为当前页面的完整对话历史，包含本轮输入。
    role 为 user 或 assistant或system(目前仅在最开始出现)
    content 为对应消息的正文。
    系统提示词由后台添加，前端无需提供。
    """
    data=request.get_json()
    messages=data["messages"]

    try:
        reply=run_turn(messages)
    except ConfigError:
        return {"error":"请检查后台模型配置"},500
    except QuestionNotFoundError as error:
        return {"error":str(error)},404

    return {"reply":reply}

if __name__=="__main__":
    app.run(host="127.0.0.1",port=8000)