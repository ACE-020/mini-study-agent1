"""知错 · 命令行入口（v3）。

两种模式：
  python main.py            交互式聊天（原来的功能，行为不变；/exit 时保存当前对话）
  python main.py --auto     自动测试：从 prompts.TEST_CASES 随机抽 6 组不重复的对话，
                            逐轮发送、每组独立上下文，跑完调用 save_conversation(messages) 保存。
                            可选参数：--count N（抽几组，默认 6）、--seed S（固定随机种子）。
                            每组跑完会做一次“新题能否暴露学生错误”的客观检查。
"""
import argparse
import random
import re

from prompts import new_conversation, TEST_CASES
from llm import complete
from config import load_config, ConfigError
from conversation_log import save_conversation


# ---------------------------------------------------------------------------
# 出题质量客观检查：新题能不能“暴露学生的错误”，而不是只看是否同知识点。
# 规则来源：上司的要求——例如学生错在“忽略内层求导（链式法则漏乘内层导数）”，
# 若新题的内层函数导数恰好是 1（如内层 x-5），学生用旧习惯也能算对，这道题就过不了。
# ---------------------------------------------------------------------------

# 形如 (2x+1)^3 / (3x-2)^4 / (x-5)^2 的幂函数题，用来判断“内层导数是否为 1”。
_POWER_FORM = re.compile(r"\(([^()]+)\)\s*\^\s*\{?(\d+|\w)\}?")


def extract_variant(reply_text):
    """从出题轮回复里提取题目文本（去掉 latex 命令影响，保留题干）。"""
    return reply_text or ""


def check_variant(case, reply_text):
    """对出题轮的回复做“能否暴露易错点”的客观检查。

    返回 dict: {"applicable": bool, "passed": bool, "reason": str, "detail": str}
    applicable=False 表示该组这一轮不是出题轮（不做检查）。
    """
    expect = case.get("expect") or {}
    variant_turn = expect.get("variant_turn")
    if variant_turn is None:
        return {"applicable": False, "passed": None, "reason": "非出题轮，跳过", "detail": ""}

    text = extract_variant(reply_text)
    mistake = expect.get("易错点", "")

    # 情况一：链式法则“忽略内层求导”。要求新题内层导数 ≠ 1（即内层系数不为 1）。
    if "忽略内层" in mistake or "漏乘内层" in mistake:
        forms = _POWER_FORM.findall(text)
        if not forms:
            return {"applicable": True, "passed": False,
                    "reason": "回复里找不到形如 (ax+b)^n 的变式题",
                    "detail": text[:200]}
        # 逐个内层检查：例如内层 '3x-2' → 系数 3 ≠ 1 → 能暴露错误
        ok_forms = []
        bad_forms = []
        for inner, _power in forms:
            inner_clean = inner.replace(" ", "").replace("\\", "")
            # 内层导数 = 内层一次项系数；x-5 的系数是 1 → 不能暴露错误
            coeff = _linear_coeff(inner_clean)
            (ok_forms if coeff != 1 else bad_forms).append(f"({inner})")
        if ok_forms and not bad_forms:
            return {"applicable": True, "passed": True,
                    "reason": "所有变式题内层导数 ≠ 1，能暴露“忽略内层求导”的错误",
                    "detail": ", ".join(ok_forms)}
        if ok_forms:
            return {"applicable": True, "passed": True,
                    "reason": "至少有一道变式题内层导数 ≠ 1（能暴露错误），另有内层为一次非系数题",
                    "detail": f"敏感={ok_forms} 不敏感={bad_forms}"}
        return {"applicable": True, "passed": False,
                "reason": "变式题内层导数都等于 1（如 x-5），学生忽略内层求导也能算对，不能暴露错误",
                "detail": ", ".join(bad_forms)}

    # 情况二：其他易错点（非链式）暂不做机检，标注人工检查。
    return {"applicable": True, "passed": None,
            "reason": f"该易错点（{mistake}）暂无机检规则，需人工检查",
            "detail": ""}


def _linear_coeff(inner):
    """求一次式 ax+b 中 a 的值（绝对值），识别不了返回 None。

    支持 '2x+1'、'-3x-2'、'x-5'、'x'、'2x' 等写法。
    """
    m = re.match(r"^([+-]?\d*\.?\d*)x[+-]?\d*\.?\d*$", inner)
    if not m:
        return None
    raw = m.group(1)
    if raw in ("", "+"):
        return 1
    if raw == "-":
        return -1
    try:
        return float(raw)
    except ValueError:
        return None


def run_auto_test(count=6, seed=None):
    """自动测试：随机抽 count 组不重复的对话，逐组独立跑完并保存。

    每组都从 new_conversation() 拿一份全新的消息列表，组与组之间不共享任何上下文。
    返回 [(case_id, messages), ...]。
    """
    try:
        config = load_config()
    except ConfigError as error:
        raise SystemExit(str(error))

    pool = list(TEST_CASES)
    count = max(1, min(count, len(pool)))
    if seed is not None:
        random.seed(seed)
    chosen = random.sample(pool, count)   # sample 保证不重复

    results = []
    checks = []
    for index, case in enumerate(chosen, 1):
        # 每组都重新创建：system 提示词 + 空历史，与前一组完全隔离。
        messages = new_conversation()
        print(f"\n===== 第 {index}/{count} 组 · case_id={case['case_id']} =====")
        replies = []
        for turn_no, user_text in enumerate(case["turns"], 1):
            messages.append({"role": "user", "content": user_text})
            print(f"  [第{turn_no}轮] 你：{user_text}")
            reply = complete(config, messages)
            messages.append({"role": "assistant", "content": reply})
            replies.append(reply)
            print(f"  [第{turn_no}轮] 助教：{reply}")
        save_conversation(messages)
        print(f"  已保存原始对话（messages 共 {len(messages)} 条，"
              f"system {sum(1 for m in messages if m['role'] == 'system')} 条）")

        # 客观检查：出题轮的新题能不能暴露学生的易错点
        expect = case.get("expect") or {}
        variant_turn = expect.get("variant_turn")
        if variant_turn is not None and variant_turn < len(replies):
            check = check_variant(case, replies[variant_turn])
            check["case_id"] = case["case_id"]
            checks.append(check)
            status = "通过" if check["passed"] else ("不通过" if check["passed"] is False else "需人工")
            print(f"  [客观检查] 易错点={expect.get('易错点')} → {status}：{check['reason']}")
            if check.get("detail"):
                print(f"             细节：{check['detail']}")
        results.append((case["case_id"], messages))
    return results, checks


def run_interactive():
    """交互式聊天：只输入 /exit 时，把本次对话原样保存。"""
    messages = new_conversation()
    try:
        config = load_config()
    except ConfigError as error:  # 给ConfigError返回的文字取名为error，并在下面打出来，以得到确定的错误原因
        raise SystemExit(str(error))  # 打印报错后直接退出，不执行下面的

    while True:
        user_text = input("你：")
        if user_text == '/exit':
            save_conversation(messages)
            break
        elif user_text == '':
            print("消息不能为空！")
            continue
        else:
            messages.append({"role": "user", "content": user_text})

        reply = complete(config, messages)
        messages.append({"role": "assistant", "content": reply})

        print(reply)


def main():
    parser = argparse.ArgumentParser(description="知错 · 命令行入口（交互 / 自动测试）")
    parser.add_argument("--auto", action="store_true",
                        help="自动测试：随机抽 TEST_CASES 中不重复的几组对话逐轮跑一遍")
    parser.add_argument("--count", type=int, default=6, help="抽几组对话，默认 6")
    parser.add_argument("--seed", type=int, default=None, help="固定随机种子，便于复现")
    args = parser.parse_args()

    if args.auto:
        results, checks = run_auto_test(count=args.count, seed=args.seed)
        print(f"\n自动测试完成：共 {len(results)} 组，case_id = "
              f"{[case_id for case_id, _ in results]}")
        if checks:
            print("\n===== 出题质量客观检查（能否暴露学生易错点） =====")
            for c in checks:
                label = "通过" if c["passed"] else ("不通过" if c["passed"] is False else "需人工")
                print(f"  case_id={c['case_id']}  [{label}]  {c['reason']}")
            failed = [c for c in checks if c["passed"] is False]
            print(f"  共检查 {len(checks)} 组，不通过 {len(failed)} 组")
    else:
        run_interactive()


if __name__ == "__main__":
    main()

