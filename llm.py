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

