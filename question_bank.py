"""成员A 负责的模块：本地题库（第二阶段第 2 周，题目卡片版）。

对外接口（供成员D 的网页后台调用）：
    save_question(content, *, wrong_answer=None, error_reason=None, knowledge_points=None,
                  source=None, parent_id=None, is_collected=True) -> int
        保存一道题目，返回新编号。仍可只传正文。知识点未填时存为空列表。
    get_question(question_id: int) -> dict
        按编号读取完整题目（未收录的题目也能按编号读到）。
    update_question(question_id: int, changes: dict) -> dict
        按编号只更新 changes 里给出的字段，返回修改后的完整记录。
    list_questions() -> list
        只返回已收录（is_collected 为 True）的题目，空题库返回 []。

一道题目包含八个字段：
    {
      "id": 17,                                        # 编号，由本模块分配，编辑/收录都不变
      "content": "求 (2x+1)³ 的导数",                   # 题干，不能为空
      "wrong_answer": "3(2x+1)²",                      # 错误解答，可为 null
      "error_reason": "忘记乘内层导数",                 # 错误原因，可为 null
      "knowledge_points": ["复合函数求导", "链式法则"],  # 知识点，未填为 []
      "source": "练习册第 32 页第 6 题",                # 来源，可为 null
      "parent_id": null,                               # 原题为 null；变式题填直接来源题号
      "is_collected": true                             # 是否收录；false 不会出现在题库列表里
    }

存储：本文件所在目录下的 data/questions.json，程序重启后仍能读回。
      上周只存了 id 和 content 的旧记录，读取时自动补齐默认字段，并按“已收录”处理。
自测时可用环境变量 QUESTION_BANK_PATH 临时指定另一个文件，避免污染真实题库。
"""

import json
import os
from pathlib import Path
import tempfile
import threading

# 题库文件默认放在项目根目录的 data/ 下，和本文件同级，不依赖启动时的当前目录。
PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_BANK_PATH = PROJECT_ROOT / "data" / "questions.json"

# 同一进程内可能有多个请求同时读写（网页后台是多线程），用锁保证排队进行。
_LOCK = threading.RLock()

# 一道题目的八个字段，顺序固定。
FIELDS = (
    "id", "content", "wrong_answer", "error_reason",
    "knowledge_points", "source", "parent_id", "is_collected",
)

# 可以经 update_question 修改的字段（id 由题库分配，不能改）。
EDITABLE_FIELDS = (
    "content", "wrong_answer", "error_reason", "knowledge_points",
    "source", "parent_id", "is_collected",
)

# 可为空（None）的文字字段。
TEXT_FIELDS = ("wrong_answer", "error_reason", "source")


class QuestionNotFoundError(LookupError):
    """按编号找不到题目。调用方捕获后打印 str(error) 即可。"""


def _bank_path():
    """返回本次使用的题库文件路径；环境变量给了就用它，否则用默认路径。"""
    override = os.environ.get("QUESTION_BANK_PATH", "").strip()
    return Path(override) if override else DEFAULT_BANK_PATH


def _normalize(question):
    """把一条记录补齐成固定的八个字段，返回新字典。

    上周的旧记录只有 id 和 content：缺的知识点补成空列表，其余文字字段补 None，
    没有 is_collected 的按 True（已收录）处理，编号保持原样。
    """
    points = question.get("knowledge_points")
    return {
        "id": question["id"],
        "content": question["content"],
        "wrong_answer": question.get("wrong_answer"),
        "error_reason": question.get("error_reason"),
        "knowledge_points": list(points) if isinstance(points, list) else [],
        "source": question.get("source"),
        "parent_id": question.get("parent_id"),
        "is_collected": bool(question.get("is_collected", True)),
    }


def _load(path):
    """读取题库文件内容。

    文件还不存在时返回空题库；文件存在但读不动或格式不对时抛 ValueError，
    不去猜内容、也不自动覆盖原文件。
    """
    if not path.exists():
        return {"next_id": 1, "questions": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError("题库文件无法读取或内容已损坏：" + str(path)) from exc
    if (not isinstance(data, dict)
            or not isinstance(data.get("questions"), list)
            or not isinstance(data.get("next_id"), int)):
        raise ValueError("题库文件格式不对：" + str(path))
    questions = []
    for item in data["questions"]:
        if (not isinstance(item, dict)
                or isinstance(item.get("id"), bool)
                or not isinstance(item.get("id"), int)
                or not isinstance(item.get("content"), str)):
            raise ValueError("题库文件格式不对：" + str(path))
        questions.append(_normalize(item))
    # 编号不重复：取文件里的 next_id 与“现有最大编号 + 1”中较大的那个。
    next_id = max(data["next_id"], max((q["id"] for q in questions), default=0) + 1)
    return {"next_id": next_id, "questions": questions}


def _save(path, data):
    """把题库写回文件。

    先完整写入同目录的临时文件，再一次性替换目标文件：
    写到一半出错时，原题库文件保持原样，不会留下半截 JSON。
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=str(path.parent), prefix=".questions-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(data, file, ensure_ascii=False, indent=2)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.remove(temporary)


def _check_content(value):
    """题干必须是非空字符串；原样返回，不去空格、不改写。"""
    if not isinstance(value, str) or not value.strip():
        raise ValueError("题目正文必须是非空字符串。")
    return value


def _check_text_field(name, value):
    """可空的文字字段：None 或字符串。"""
    if value is not None and not isinstance(value, str):
        raise ValueError("字段 {} 应为字符串或 None。".format(name))
    return value


def _check_knowledge_points(value):
    """知识点：字符串列表；None 当成空列表。返回新列表，避免调用方之后改了影响题库。"""
    if value is None:
        return []
    if isinstance(value, str) or not isinstance(value, list):
        raise ValueError("knowledge_points 应为字符串列表，例如 [\"链式法则\"]。")
    for item in value:
        if not isinstance(item, str) or not item.strip():
            raise ValueError("knowledge_points 里的每一项都应是非空字符串。")
    return list(value)


def _check_is_collected(value):
    """收录状态只能是 True 或 False（不接受 0/1、字符串）。"""
    if not isinstance(value, bool):
        raise ValueError("is_collected 只能是 True 或 False。")
    return value


def _check_parent_id(value, data, self_id):
    """父题编号：None，或题库里已存在的另一个题目编号。"""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError("parent_id 应为题目编号（正整数）或 None。")
    if value == self_id:
        raise ValueError("parent_id 不能指向题目自己。")
    if not any(q["id"] == value for q in data["questions"]):
        raise ValueError("parent_id 指向的题目不存在：{}".format(value))
    return value


def _check_question_id(question_id):
    """题目编号必须是 int（bool 不算），字符串请调用方先转换。"""
    if isinstance(question_id, bool) or not isinstance(question_id, int):
        raise TypeError("题目编号应为整数。")
    return question_id


def save_question(content: str, *, wrong_answer=None, error_reason=None,
                  knowledge_points=None, source=None, parent_id=None,
                  is_collected=True) -> int:
    """保存一道题目，返回新编号。

    参数：
        content: 题干原文（不能为空，None、空串、纯空白都会被拒绝）；原样保存，不改写。
        wrong_answer: 错误解答，可不填（None）。
        error_reason: 错误原因，可不填（None）。
        knowledge_points: 知识点列表（字符串列表）；不填时存为空列表 []。
        source: 题目来源，可不填（None）。
        parent_id: 变式题的直接来源题号；普通原题不填（None）。
                   填了就必须是题库里已有的编号，且不能指向自己。
        is_collected: 是否收录进错题本，默认 True（用户手动保存即收录）。
                      下周 AI 自动整理的临时题传 False；用户确认后再用 update_question 改成 True。
        除 content 外都要按名字传，例如 save_question("题干", error_reason="漏乘内层导数")。

    返回：
        int，新题目的编号（从 1 开始递增，重启后接着上次的编号继续）。

    异常：
        ValueError：题干为空，或字段类型不对，或 parent_id 不存在 / 指向自己。

    例子：
        save_question("求 (2x+1)³ 的导数")
        -> 1
        save_question("解 3x+2=11", is_collected=False)
        -> 2
        save_question("求 (5x-2)⁴ 的导数", parent_id=1, knowledge_points=["链式法则"])
        -> 3，且这条记录的 parent_id 是 1
    """
    with _LOCK:
        path = _bank_path()
        data = _load(path)
        question_id = data["next_id"]
        question = {
            "id": question_id,
            "content": _check_content(content),
            "wrong_answer": _check_text_field("wrong_answer", wrong_answer),
            "error_reason": _check_text_field("error_reason", error_reason),
            "knowledge_points": _check_knowledge_points(knowledge_points),
            "source": _check_text_field("source", source),
            "parent_id": _check_parent_id(parent_id, data, self_id=question_id),
            "is_collected": _check_is_collected(is_collected),
        }
        data["questions"].append(question)
        data["next_id"] = question_id + 1
        _save(path, data)
        return question_id


def get_question(question_id: int) -> dict:
    """按编号读取一道题目（未收录的题目也能读到）。

    参数：
        question_id: 题目编号，必须是 int（网页路由传来的字符串请先转成 int）。

    返回：
        dict，完整的八个字段，例如
        {"id": 1, "content": "求 x² 的导数", "wrong_answer": None, "error_reason": None,
         "knowledge_points": [], "source": None, "parent_id": None, "is_collected": True}。

    异常：
        TypeError：question_id 不是 int。
        QuestionNotFoundError：该编号不存在（是 LookupError 的子类，可单独捕获）。

    例子：
        get_question(1)
        -> {"id": 1, "content": "求 (2x+1)³ 的导数", ...}（八个字段齐全）
    """
    _check_question_id(question_id)
    with _LOCK:
        data = _load(_bank_path())
    for question in data["questions"]:
        if question["id"] == question_id:
            return _normalize(question)
    raise QuestionNotFoundError("没有编号为 {} 的题目。".format(question_id))


def update_question(question_id: int, changes: dict) -> dict:
    """按编号修改题目中给出的字段，返回修改后的完整记录。

    参数：
        question_id: 要修改的题目编号（int）。
        changes: dict，只写要改的字段，没写的字段保持原值。
                 可改字段：content、wrong_answer、error_reason、knowledge_points、
                 source、parent_id、is_collected。编号 id 不能改。
                 文字字段传 None 表示清空；knowledge_points 传 None 或 [] 都存成 []。

    返回：
        dict，修改后的完整八字段题目，编号不变。

    异常：
        TypeError：question_id 不是 int，或 changes 不是 dict。
        QuestionNotFoundError：编号不存在。
        ValueError：changes 里有不能改的字段（如 id）、字段类型不对、content 为空、
                    parent_id 不存在或指向自己。
                    出现异常时题库文件里这条记录保持原样，不会被改一半。

    例子：
        update_question(2, {"is_collected": True})
        -> 编号 2 的题目 is_collected 变成 True，其余字段不变，编号还是 2
        update_question(2, {"error_reason": "忘记乘内层导数"})
        -> 只改 error_reason，其他字段保持上一次保存的值
    """
    _check_question_id(question_id)
    if not isinstance(changes, dict):
        raise TypeError("changes 应是字典，例如 {\"error_reason\": \"忘记乘内层导数\"}。")
    unknown = [key for key in changes if key not in EDITABLE_FIELDS]
    if unknown:
        raise ValueError("不能修改这些字段：{}；可改字段为：{}。".format(
            "、".join(str(key) for key in unknown), "、".join(EDITABLE_FIELDS)))

    with _LOCK:
        path = _bank_path()
        data = _load(path)
        target = None
        for question in data["questions"]:
            if question["id"] == question_id:
                target = question
                break
        if target is None:
            raise QuestionNotFoundError("没有编号为 {} 的题目。".format(question_id))

        # 先在一个副本上校验并改完，全部合法才写回文件；中途报错原记录不受影响。
        updated = dict(target)
        if "content" in changes:
            updated["content"] = _check_content(changes["content"])
        for name in TEXT_FIELDS:
            if name in changes:
                updated[name] = _check_text_field(name, changes[name])
        if "knowledge_points" in changes:
            updated["knowledge_points"] = _check_knowledge_points(changes["knowledge_points"])
        if "parent_id" in changes:
            updated["parent_id"] = _check_parent_id(changes["parent_id"], data, self_id=question_id)
        if "is_collected" in changes:
            updated["is_collected"] = _check_is_collected(changes["is_collected"])

        target.update(updated)
        _save(path, data)
        return _normalize(target)


def list_questions() -> list:
    """列出已收录的题目（is_collected 为 True），按编号从小到大排列。

    未收录的题目不会出现在列表里，但仍可以用 get_question(编号) 读到。
    返回的每条记录都是完整的八个字段。

    返回：
        list，例如 [{"id": 1, "content": "求 x² 的导数", ...}]；一道题也没有时返回 []。

    例子：
        list_questions()
        -> [{"id": 1, "content": "求 (2x+1)³ 的导数", ...}]
    """
    with _LOCK:
        data = _load(_bank_path())
    collected = [q for q in data["questions"] if q["is_collected"]]
    collected.sort(key=lambda q: q["id"])
    return [_normalize(q) for q in collected]


if __name__ == "__main__":
    # 自测：用临时题库文件，不碰真实的 data/questions.json，也不联网。
    # 用法：python question_bank.py
    import shutil
    import subprocess
    import sys

    temp_dir = tempfile.mkdtemp(prefix="qbank-selftest-")
    main_bank = os.path.join(temp_dir, "questions.json")
    legacy_bank = os.path.join(temp_dir, "legacy.json")
    os.environ["QUESTION_BANK_PATH"] = main_bank
    try:
        print("== 1. 空题库应返回 [] ==")
        assert list_questions() == []
        print("  [通过] list_questions() == []")

        print("== 2. 存两题：一题已收录，一题未收录 ==")
        first = save_question(
            "求 (2x+1)³ 的导数",
            wrong_answer="3(2x+1)²",
            error_reason="忘记乘内层导数",
            knowledge_points=["复合函数求导", "链式法则"],
            source="练习册第 32 页第 6 题",
        )
        second = save_question("解 3x+2=11", is_collected=False)
        assert (first, second) == (1, 2), (first, second)
        print("  [通过] 编号为", first, "和", second)

        print("== 3. 八字段齐全，默认值正确 ==")
        q1 = get_question(1)
        assert set(q1) == set(FIELDS), q1
        assert q1 == {
            "id": 1,
            "content": "求 (2x+1)³ 的导数",
            "wrong_answer": "3(2x+1)²",
            "error_reason": "忘记乘内层导数",
            "knowledge_points": ["复合函数求导", "链式法则"],
            "source": "练习册第 32 页第 6 题",
            "parent_id": None,
            "is_collected": True,
        }, q1
        q2 = get_question(2)
        assert q2["knowledge_points"] == [] and q2["wrong_answer"] is None, q2
        assert q2["is_collected"] is False, q2
        print("  [通过] 第一题八字段与预期完全一致；第二题未填字段为 None / []")

        print("== 4. 列表只显示已收录的题（第一题） ==")
        listed = list_questions()
        assert [q["id"] for q in listed] == [1], listed
        print("  [通过] 列表编号为", [q["id"] for q in listed])

        print("== 5. 按编号都能读到，未收录也能读 ==")
        assert get_question(2) == q2
        print("  [通过] get_question(2) 可读，is_collected =", q2["is_collected"])

        print("== 6. 收录第二题：编号不变，列表变成两题 ==")
        changed = update_question(2, {"is_collected": True})
        assert changed["id"] == 2 and changed["is_collected"] is True, changed
        assert changed["content"] == "解 3x+2=11" and changed["knowledge_points"] == [], changed
        assert [q["id"] for q in list_questions()] == [1, 2]
        print("  [通过] 编号仍为 2，列表编号为", [q["id"] for q in list_questions()])

        print("== 7. 同一题改两次：只改传入字段，题数和编号不变 ==")
        update_question(2, {"error_reason": "移项没变号"})
        after_once = update_question(2, {"error_reason": "移项忘记变号", "knowledge_points": ["一元一次方程"]})
        assert after_once["id"] == 2, after_once
        assert after_once["error_reason"] == "移项忘记变号", after_once
        assert after_once["knowledge_points"] == ["一元一次方程"], after_once
        assert after_once["content"] == "解 3x+2=11", after_once
        assert after_once["wrong_answer"] is None, after_once
        assert [q["id"] for q in list_questions()] == [1, 2]
        print("  [通过] 编号仍为 2，列表仍是 [1, 2]，未传字段保持原值")

        print("== 8. 变式题填写 parent_id；知识点默认为空列表 ==")
        third = save_question("求 (5x-2)⁴ 的导数", parent_id=1, knowledge_points=["链式法则"])
        q3 = get_question(third)
        assert third == 3 and q3["parent_id"] == 1 and q3["is_collected"] is True, q3
        assert q3["knowledge_points"] == ["链式法则"], q3
        print("  [通过] 编号 3 的 parent_id =", q3["parent_id"])

        print("== 9. 非法输入被拒绝，且不破坏已有记录 ==")
        before = get_question(1)
        bad_calls = [
            lambda: save_question("   "),                       # 空题干
            lambda: save_question("题", is_collected="yes"),    # 收录状态不是 bool
            lambda: save_question("题", knowledge_points="链式"),  # 知识点不是列表
            lambda: save_question("题", parent_id=999),         # 父题不存在
            lambda: save_question("题", parent_id=4),           # 父题指向自己（下一个编号是 4）
            lambda: update_question(1, {"id": 10}),             # 不能改编号
            lambda: update_question(1, {"no_such_field": 1}),   # 不能改未知字段
            lambda: update_question(1, {"content": ""}),        # 改后题干为空
            lambda: update_question(1, {"parent_id": 1}),       # 父题指向自己
            lambda: update_question(1, {"is_collected": 1}),    # 不是 bool
            lambda: update_question(1, {"error_reason": 5}),    # 不是字符串或 None
        ]
        for call in bad_calls:
            try:
                call()
            except (ValueError, TypeError):
                continue
            raise AssertionError("非法输入没有被拒绝")
        assert get_question(1) == before, "非法更新改动了原记录"
        try:
            update_question(999, {"error_reason": "x"})
        except QuestionNotFoundError as error:
            print("  [通过]", error)
        else:
            raise AssertionError("不存在的编号没有报错")
        try:
            get_question("1")
        except TypeError as error:
            print("  [通过] 字符串编号被拒绝：", error)
        else:
            raise AssertionError("字符串编号没有报错")
        assert [q["id"] for q in list_questions()] == [1, 2, 3]
        print("  [通过] 11 种非法调用均被拒绝，题库仍为 3 题、记录未变")

        print("== 10. 重启后仍能读回（换新进程读同一个题库文件） ==")
        probe = (
            "from question_bank import get_question, list_questions;"
            "q = get_question(2);"
            "items = list_questions();"
            "print(q['id'], q['error_reason'], q['knowledge_points'], q['is_collected']);"
            "print(len(items), [x['id'] for x in items])"
        )
        child_env = dict(os.environ, PYTHONIOENCODING="utf-8")
        result = subprocess.run(
            [sys.executable, "-c", probe],
            cwd=str(PROJECT_ROOT),
            env=child_env,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        if result.returncode != 0:
            raise AssertionError("新进程读取失败：" + result.stderr)
        lines = result.stdout.strip().splitlines()
        assert lines[0] == "2 移项忘记变号 ['一元一次方程'] True", lines
        assert lines[1] == "3 [1, 2, 3]", lines
        print("  [通过] 新进程读到：", lines[0])
        print("  [通过] 新进程列表：", lines[1])

        print("== 11. 兼容上周只有 id/content 的旧题库文件 ==")
        with open(legacy_bank, "w", encoding="utf-8") as file:
            json.dump({"next_id": 3, "questions": [
                {"id": 1, "content": "旧题一：求 x² 的导数"},
                {"id": 2, "content": "旧题二：求 x³ 的导数"},
            ]}, file, ensure_ascii=False)
        os.environ["QUESTION_BANK_PATH"] = legacy_bank
        old_one = get_question(1)
        assert old_one == {
            "id": 1,
            "content": "旧题一：求 x² 的导数",
            "wrong_answer": None,
            "error_reason": None,
            "knowledge_points": [],
            "source": None,
            "parent_id": None,
            "is_collected": True,
        }, old_one
        assert [q["id"] for q in list_questions()] == [1, 2]
        assert save_question("旧库里的新题") == 3
        updated_old = update_question(1, {"error_reason": "补填的错因"})
        assert updated_old["id"] == 1 and updated_old["is_collected"] is True, updated_old
        print("  [通过] 旧记录补齐八字段、按已收录处理、编号保留，新题编号接着是 3")

        print("全部自测通过。")
    finally:
        os.environ.pop("QUESTION_BANK_PATH", None)
        shutil.rmtree(temp_dir, ignore_errors=True)
