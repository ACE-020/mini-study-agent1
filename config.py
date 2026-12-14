"""成员A 负责的模块：模型配置。

职责范围（只做这三件事）：
  1. 从环境变量读出 API Key、服务地址、模型名；
  2. 缺项时给出人能看懂的中文提示，不要把 Key 泄漏到报错信息里；
  3. 返回约定好的 config 字典，交给成员B 的 complete(config, messages) 使用。

约定返回值（与 README 的"共用数据格式"一致）：
    {"api_key": str, "base_url": str, "model": str}

本文件只依赖标准库，不联网、不写文件，方便单测。
"""

import os

# 团队统一默认值：终端没设 LLM_BASE_URL / LLM_MODEL 时用这两个兜底。
# 这两项已由组长定下：base_url = https://api.deepseek.com，model = deepseek-flash。
# 全项目只保留这一个来源；如果 main.py 里还有手写值，接线后要删掉，避免两处不一致。
DEFAULT_BASE_URL = "https://api.deepseek.com"
DEFAULT_MODEL = "deepseek-flash"

ENV_API_KEY = "LLM_API_KEY"
ENV_BASE_URL = "LLM_BASE_URL"
ENV_MODEL = "LLM_MODEL"


class ConfigError(RuntimeError):
    """配置缺失或格式不合法。调用方捕获后打印 str(e) 即可，不会带出密钥。"""


def _read_env(name):
    """读一个环境变量，去掉首尾空白；没设就返回空串。"""
    value = os.environ.get(name, "")
    if not isinstance(value, str): #判断value是否是字符串类型
        return ""
    return value.strip() #如果是，把前后空格去掉


def load_config():
    """读取模型配置。

    返回：{"api_key": str, "base_url": str, "model": str}
    抛出：ConfigError（缺 API Key 或地址格式不对）
    """
    api_key = _read_env(ENV_API_KEY)
    base_url = _read_env(ENV_BASE_URL) or DEFAULT_BASE_URL
    model = _read_env(ENV_MODEL) or DEFAULT_MODEL

    # 测试预言1：在终端设置 LLM_API_KEY 后，CLI 能用它请求模型。
    if not api_key:
        raise ConfigError(
            "没有读到 API Key。请先在终端设置环境变量 " + ENV_API_KEY + " 再运行。\n"
            "  Windows CMD   : set LLM_API_KEY=sk-xxxx\n"
            "  PowerShell    : $env:LLM_API_KEY=\"sk-xxxx\"\n"
            "  Git Bash/macOS: export LLM_API_KEY=sk-xxxx"
        )

    if not base_url.startswith(("http://", "https://")):
        raise ConfigError("服务地址格式不对，应以 http:// 或 https:// 开头：" + base_url)

    if not model:
        raise ConfigError("模型名称不能为空，请设置 " + ENV_MODEL + "。")

    return {
        "api_key": api_key,
        # 去掉末尾的 /，避免拼出 //chat/completions
        "base_url": base_url.rstrip("/"),
        "model": model,
    }


def mask(secret):
    """把 Key 打码，自测或日志里只显示前后几位。"""
    if not secret:
        return "(空)"
    if len(secret) <= 8:
        return "*" * len(secret)
    return secret[:4] + "*" * (len(secret) - 8) + secret[-4:]


if __name__ == "__main__":
    # 自测：不联网，只验证读取和环境变量覆盖的逻辑。
    # 用法：python config.py
    import sys

    print("== 1. 正常读取 ==")
    try:
        config = load_config()
        print("  api_key :", mask(config["api_key"]))
        print("  base_url:", config["base_url"])
        print("  model   :", config["model"])
        assert set(config) == {"api_key", "base_url", "model"}
        assert all(isinstance(v, str) and v for v in config.values())
    except ConfigError as exc:
        print("  [未通过] ", exc)

    print("== 2. 缺 API Key 时应报错 ==")
    old = os.environ.pop(ENV_API_KEY, None) #把这玩意拿出来给old，如果没有也不要报错，返回None
    try:
        load_config()
        print("  [未通过] 没有 Key 居然没报错")
    except ConfigError:
        print("  [通过] 已抛出 ConfigError")
    finally:
        if old is not None:
            os.environ[ENV_API_KEY] = old

    print("== 3. 环境变量应覆盖默认值 ==")
    os.environ[ENV_API_KEY] = "sk-test-0123456789"
    os.environ[ENV_BASE_URL] = "https://example.com/v1/"
    os.environ[ENV_MODEL] = "test-model"
    try:
        config = load_config()
        assert config["base_url"] == "https://example.com/v1", config["base_url"] #表示断言，如果确实等于就继续，不等于就报错，并抛出逗号后的内容
        assert config["model"] == "test-model"
        print("  [通过] 地址末尾的 / 已去掉:", config["base_url"])
    finally:
        for name in (ENV_API_KEY, ENV_BASE_URL, ENV_MODEL):
            os.environ.pop(name, None)

    sys.exit(0)
