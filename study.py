from llm import complete
from prompts import new_conversation
from config import load_config
from question_bank import get_question

def build_model_messages(messages):
    """
    接收原始messages，组装系统提示词，将引用题目id转换为题目并嵌入content。
    
    输入：messages，形如[
                {"role": "user", "content": "求x²的导数"},
                {"role": "assistant", "content": "2x"},
                {"role": "user", "content": "再出一道类似的题"}
            ]；
    输出：model_messages->list[dict,dict,...]
    """
    model_messages=new_conversation()

    for message in messages:
        role=message.get("role")
        content=message.get("content")

        if message.get("question_ids"): #不存在返回None，同时可处理空列表     
            question_id=message["question_ids"][0] #question_ids:list

            question=get_question(question_id)

            text=f"引用题目：{question['content']}"

            if question["error_reason"]:
                text+=f"\n错因：{question['error_reason']}"

            content=f"{text}\n用户：{content}"

        model_messages.append({"role":role,"content":content})
    return model_messages

def run_turn(messages):
    """
    接收消息，返回模型回复。
    
    输入：messages，形如[
                {"role": "user", "content": "求x²的导数"},
                {"role": "assistant", "content": "2x"},
                {"role": "user", "content": "再出一道类似的题"}
            ]；
    输出：reply->string
    """
    model_messages=build_model_messages(messages)

    config=load_config()
    return complete(config,model_messages)
