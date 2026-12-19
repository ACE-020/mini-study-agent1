# -*- coding: utf-8 -*-
"""自动测试：固定测试集 + 随机抽组运行器 + 出题质量客观检查。

一个文件同时包含：
  1. TEST_CASES       —— 固定测试集（8 组，每组 3 轮，贴近真实学生口吻）
  2. check_variant()  —— 出题质量客观检查（新题能不能暴露学生的易错点）
  3. run_auto_test()  —— 随机抽 N 组不重复对话，逐组独立上下文跑完并保存

用法：
    python auto_test.py                 # 随机抽 6 组不重复对话
    python auto_test.py --count 4       # 抽 4 组
    python auto_test.py --seed 7        # 固定随机种子，便于复现
    python auto_test.py --all           # 跑全部 8 组

注意：所有对话都会被保存到 conversations.jsonl（通过 save_conversation），
包括“效果不好/暴露模型漏洞”的对话，供后续改进时重点复看。
"""
import argparse
import random
import re

from prompts import new_conversation
from llm import complete
from config import load_config, ConfigError
from conversation_log import save_conversation


# --------------------------------------------------------------------------
# 固定测试集（turns 依次发送，组与组之间互不干扰）
# 格式：{"case_id": 编号, "turns": [...], "expect": {"易错点": ..., "variant_turn": 出题轮}}
# --------------------------------------------------------------------------
TEST_CASES = [
    {
        "case_id": 1,
        "turns": [
            "讲解怎样对（2x+1）^3求导",
            "再出一道类似的",
            "这两道题有什么共同点",
        ],
        "expect": {"易错点": "链式法则漏乘内层导数（忽略内层求导）", "variant_turn": 1},
    },
    {
        "case_id": 2,
        "turns": [
            "sinx的导数为什么是cosx啊，我背下来了但是不理解",
            "那cosx的导数呢，也是这么推的吗",
            "能不能把这两个总结成一句话给我记住",
        ],
        "expect": {"易错点": "只背不推导、符号弄反（cosx 求导应为 -sinx）", "variant_turn": None},
    },
    {
        "case_id": 3,
        "turns": [
            "我们老师说求极限抓大头就行，那是啥意思",
            "那这个题用抓大头能做吗：(3x^2+2x)/(x^2-5)，x趋近无穷",
            "如果分子分母最高次一样呢",
        ],
        "expect": {"易错点": "抓大头误用（x→0 时也抓最高次、带根号时不看最高次）", "variant_turn": None},
    },
    {
        "case_id": 4,
        "turns": [
            "等差数列求和公式我老是记混，怎么办",
            "帮我出两道等差求和的练习题",
            "第二题能用第一题的方法做吗",
        ],
        "expect": {"易错点": "求和公式记混（首项+末项 vs 首项+公差）", "variant_turn": 1},
    },
    {
        "case_id": 5,
        "turns": [
            "求函数 y=x^2-4x+3 在区间 [0,3] 上的最小值",
            "我算出来是 -1，对吗",
            "为什么不能直接把 x=2 代进去",
        ],
        "expect": {"易错点": "顶点/端点比较遗漏（闭区间上最值要比较端点）", "variant_turn": None},
    },
    {
        "case_id": 6,
        "turns": [
            "这道题不会：已知 a+b=5，ab=6，求 a^2+b^2",
            "我只想到把 a 和 b 解出来，还有别的办法吗",
            "那 a^3+b^3 也能这么求吗",
        ],
        "expect": {"易错点": "整体代换 vs 解出 a,b（不会用 a+b、ab 表示）", "variant_turn": None},
    },
    {
        "case_id": 7,
        "turns": [
            "老师，我的错题本上有一道分式方程题，但我想不起题目了",
            "大概就是 (x+1)/(x-1)=3 这种",
            "解的时候为什么要检验",
        ],
        "expect": {"易错点": "分式方程忘记检验增根", "variant_turn": None},
    },
    {
        "case_id": 8,
        "turns": [
            "函数的单调性和导数到底有什么关系",
            "那导数等于 0 的点一定是最值点吗",
            "举个例子说明一下",
        ],
        "expect": {"易错点": "把导数=0 当成极值点（漏 f'' 或两侧符号）", "variant_turn": None},
    },
]


# --------------------------------------------------------------------------
# 出题质量客观检查：新题能不能暴露学生的错误，而不是只看“同一知识点”。
# 例：学生错在“忽略内层求导（链式法则漏乘内层导数）”，若新题内层导数是 1
#    （如内层 x-5），学生用旧习惯也能算对，过不了；内层导数 ≠ 1 才通过。
# --------------------------------------------------------------------------

# 形如 (2x+1)^3 / (3x-2)^4 / (x-5)^2 的幂函数题
_POWER_FORM = re.compile(r"\(([^()]+)\)\s*\^\s*\{?(\d+|\w)\}?")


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


def check_variant(case, reply_text):
    """对出题轮的回复做“能否暴露易错点”的客观检查。

    返回 dict: {"applicable": bool, "passed": bool|None, "reason": str, "detail": str}
    passed 为 None 表示该易错点暂无机检规则（需人工检查）。
    """
    expect = case.get("expect") or {}
    variant_turn = expect.get("variant_turn")
    if variant_turn is None:
        return {"applicable": False, "passed": None, "reason": "非出题轮，跳过", "detail": ""}

    text = reply_text or ""
    mistake = expect.get("易错点", "")

    # 链式法则“忽略内层求导”：要求新题内层导数 ≠ 1（即内层系数不为 1）
    if "忽略内层" in mistake or "漏乘内层" in mistake:
        forms = _POWER_FORM.findall(text)
        if not forms:
            return {"applicable": True, "passed": False,
                    "reason": "回复里找不到形如 (ax+b)^n 的变式题",
                    "detail": text[:200]}
        ok_forms, bad_forms = [], []
        for inner, _power in forms:
            inner_clean = inner.replace(" ", "").replace("\\", "")
            coeff = _linear_coeff(inner_clean)
            (ok_forms if coeff != 1 else bad_forms).append(f"({inner})")
        if ok_forms and not bad_forms:
            return {"applicable": True, "passed": True,
                    "reason": "所有变式题内层导数 ≠ 1，能暴露“忽略内层求导”的错误",
                    "detail": ", ".join(ok_forms)}
        if ok_forms:
            return {"applicable": True, "passed": True,
                    "reason": "至少有一道变式题内层导数 ≠ 1（能暴露错误），另有内层系数为 1 的题",
                    "detail": f"敏感={ok_forms} 不敏感={bad_forms}"}
        return {"applicable": True, "passed": False,
                "reason": "变式题内层导数都等于 1（如 x-5），学生忽略内层求导也能算对，不能暴露错误",
                "detail": ", ".join(bad_forms)}

    # 其他易错点暂无机检规则，标注人工检查
    return {"applicable": True, "passed": None,
            "reason": f"该易错点（{mistake}）暂无机检规则，需人工检查",
            "detail": ""}


def run_auto_test(count=6, seed=None):
    """随机抽 count 组不重复的对话，逐组独立跑完并保存。

    每组都从 new_conversation() 拿一份全新的消息列表（system + 空历史），
    组与组之间不共享任何上下文。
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
        # 每组都重新创建：system 提示词 + 空历史，与前一组完全隔离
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

        # 出题质量客观检查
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


def main():
    parser = argparse.ArgumentParser(description="自动测试：测试集 + 随机抽组运行器")
    parser.add_argument("--count", type=int, default=6, help="抽几组对话，默认 6")
    parser.add_argument("--seed", type=int, default=None, help="固定随机种子，便于复现")
    parser.add_argument("--all", action="store_true", help="跑全部 8 组（忽略 --count）")
    args = parser.parse_args()

    count = len(TEST_CASES) if args.all else args.count
    results, checks = run_auto_test(count=count, seed=args.seed)
    print(f"\n自动测试完成：共 {len(results)} 组，case_id = "
          f"{[case_id for case_id, _ in results]}")
    if checks:
        print("\n===== 出题质量客观检查（能否暴露学生易错点） =====")
        for c in checks:
            label = "通过" if c["passed"] else ("不通过" if c["passed"] is False else "需人工")
            print(f"  case_id={c['case_id']}  [{label}]  {c['reason']}")
        failed = [c for c in checks if c["passed"] is False]
        print(f"  共检查 {len(checks)} 组，不通过 {len(failed)} 组")


if __name__ == "__main__":
    main()
