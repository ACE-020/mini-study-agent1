import json
from openai import OpenAI

def complete(config,messages):
    '''
    complete(config->dict,messages->list)

    参数：

    config->{
                "api_key":XXX,
                "base_url":XXX,
                "model":XXX
            }
    messages->[
                {"role":XXX,"content":XXX},
                {"role":XXX,"content":XXX},
              ]
    作用：根据配置调用大模型的API,与大模型通信

    返回：string

    '''
    client = OpenAI(
        api_key=config["api_key"],
        base_url=config["base_url"],
        timeout=60.0,
    )

    response = client.chat.completions.create(
        model=config["model"],
        messages=messages,
        max_tokens=32000,
        temperature=0,
        stream=False,
        extra_body={"thinking": {"type": "disabled"}},
    )
    back=json.loads(response.model_dump_json(indent=2)).get('choices')[0].get('message').get('content')
    return back


CARD_FIELDS = {
    "content",
    "wrong_answer",
    "error_reason",
    "knowledge_points",
}


def parse_reply(text) -> dict:
    """把模型输出的 JSON 文本整理为 reply 和 cards；格式错误时抛出 ValueError。"""
    if not isinstance(text, str):
        raise ValueError("模型回复不是字符串，无法解析。")

    payload = text.strip()
    if not payload:
        raise ValueError("模型回复为空，无法解析。")

    if payload.startswith("```"):
        first_line_break = payload.find("\n")
        if first_line_break == -1:
            raise ValueError("模型回复缺少代码围栏正文，无法解析。")
        if not payload.endswith("```"):
            raise ValueError("模型回复的代码围栏没有闭合，无法解析。")

        fence_label = payload[3:first_line_break]
        fence_label = fence_label.strip()
        fence_label = fence_label.lower()
        if fence_label != "" and fence_label != "json":
            raise ValueError("模型回复的代码围栏类型不是 JSON。")

        payload = payload[first_line_break + 1:-3]
        payload = payload.strip()

    try:
        data = json.loads(payload)
    except json.JSONDecodeError as error:
        raise ValueError("模型回复不是合法 JSON，无法解析。") from error

    if not isinstance(data, dict):
        raise ValueError("模型回复的顶层内容不是 JSON 对象。")
    if set(data) != {"reply", "cards"}:
        raise ValueError("模型回复必须只包含 reply 和 cards 两个字段。")

    reply = data["reply"]
    if not isinstance(reply, str):
        raise ValueError("模型回复的 reply 必须是字符串。")
    if not reply.strip():
        raise ValueError("模型回复的 reply 不能为空。")

    raw_cards = data["cards"]
    if not isinstance(raw_cards, list):
        raise ValueError("模型回复的 cards 必须是数组。")

    cards = []
    for index, card in enumerate(raw_cards, start=1):
        if not isinstance(card, dict):
            raise ValueError(f"第 {index} 张卡片不是 JSON 对象。")
        if set(card) != CARD_FIELDS:
            raise ValueError(f"第 {index} 张卡片的字段不符合约定。")

        content = card["content"]
        if not isinstance(content, str):
            raise ValueError(f"第 {index} 张卡片的题干必须是字符串。")
        if not content.strip():
            raise ValueError(f"第 {index} 张卡片的题干不能为空。")

        wrong_answer = card["wrong_answer"]
        error_reason = card["error_reason"]
        if wrong_answer is not None:
            if not isinstance(wrong_answer, str):
                raise ValueError(f"第 {index} 张卡片的 wrong_answer 必须是字符串或 null。")
        if error_reason is not None:
            if not isinstance(error_reason, str):
                raise ValueError(f"第 {index} 张卡片的 error_reason 必须是字符串或 null。")

        knowledge_points = card["knowledge_points"]
        if not isinstance(knowledge_points, list):
            raise ValueError(f"第 {index} 张卡片的 knowledge_points 必须是数组。")

        cleaned_knowledge_points = []
        for point in knowledge_points:
            if not isinstance(point, str):
                raise ValueError(f"第 {index} 张卡片中存在非字符串类型的知识点。")
            if not point.strip():
                raise ValueError(f"第 {index} 张卡片中存在空知识点。")
            cleaned_knowledge_points.append(point.strip())

        cleaned_wrong_answer = wrong_answer
        if isinstance(wrong_answer, str):
            if not wrong_answer.strip():
                cleaned_wrong_answer = None
            else:
                cleaned_wrong_answer = wrong_answer.strip()

        cleaned_error_reason = error_reason
        if isinstance(error_reason, str):
            if not error_reason.strip():
                cleaned_error_reason = None
            else:
                cleaned_error_reason = error_reason.strip()

        clean_card = {
            "content": content,
            "wrong_answer": cleaned_wrong_answer,
            "error_reason": cleaned_error_reason,
            "knowledge_points": cleaned_knowledge_points,
        }
        cards.append(clean_card)

    return {
        "reply": reply,
        "cards": cards,
    }

'''对于成员D的工作：接口说明：
    from llm import complete, parse_reply

    raw_text = complete(config, model_messages)
    result = parse_reply(raw_text)
    
    这里是对上面那一行的解释：
    result["reply"] 是回复正文，result["cards"] 是待建卡片列表。parse_reply 抛出的 ValueError 应由 D 捕获，避免把残缺卡片写入题库。

'''