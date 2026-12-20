"""成员A 负责的模块：本地题库的保存、按编号读取和列出全部题目。

对外接口（第二阶段第 1 周，供成员D 的网页后台调用）：
    save_question(content: str) -> int      保存一道题目，返回新编号
    get_question(question_id: int) -> dict  按编号读取一道题目
    list_questions() -> list                列出全部题目，空题库返回 []

一条题目形如：{"id": 1, "content": "求 x² 的导数"}
- 编号由本模块生成，从 1 开始递增；
- 正文是用户选中的一整条消息原文，不做提取、改写或拆分。

存储：本文件所在目录下的 data/questions.json，程序重启后仍能读回。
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


class QuestionNotFoundError(LookupError):
    """按编号找不到题目。调用方捕获后打印 str(error) 即可。"""


def _bank_path():
    """返回本次使用的题库文件路径；环境变量给了就用它，否则用默认路径。"""
    override = os.environ.get("QUESTION_BANK_PATH", "").strip()
    return Path(override) if override else DEFAULT_BANK_PATH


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
    return data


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


def save_question(content: str) -> int:
    """保存一道题目，返回新编号。

    参数：
        content: 题目正文，用户选中的一整条消息原文；原样保存，不改写、不拆分。
    返回：
        int，新保存题目的编号（从 1 开始递增，重启后接着上次的编号继续）。
    异常：
        ValueError：content 不是字符串，或去掉空白后为空。
    例子：
        >>> save_question("求 x² 的导数")
        1
        >>> save_question("求 x³ 的导数")
        2
    """
    if not isinstance(content, str) or not content.strip():
        raise ValueError("题目正文必须是非空字符串。")
    with _LOCK:
        path = _bank_path()
        data = _load(path)
        question_id = data["next_id"]
        data["questions"].append({"id": question_id, "content": content})
        data["next_id"] = question_id + 1
        _save(path, data)
        return question_id


def get_question(question_id: int) -> dict:
    """按编号读取一道题目。

    参数：
        question_id: 题目编号，必须是 int（网页路由传来的字符串请先转成 int）。
    返回：
        dict，形如 {"id": 1, "content": "求 x² 的导数"}。
    异常：
        TypeError：question_id 不是 int。
        QuestionNotFoundError：该编号不存在（是 LookupError 的子类，可单独捕获）。
    例子：
        >>> get_question(1)
        {'id': 1, 'content': '求 x² 的导数'}
    """
    if isinstance(question_id, bool) or not isinstance(question_id, int):
        raise TypeError("题目编号应为整数。")
    with _LOCK:
        data = _load(_bank_path())
    for question in data["questions"]:
        if question.get("id") == question_id:
            return {"id": question_id, "content": question["content"]}
    raise QuestionNotFoundError("没有编号为 {} 的题目。".format(question_id))


def list_questions() -> list:
    """列出全部题目，按编号从小到大排列。

    返回：
        list，形如 [{"id": 1, "content": "..."}, {"id": 2, "content": "..."}]；
        一道题也没有时返回 []。
    例子：
        >>> list_questions()
        [{'id': 1, 'content': '求 x² 的导数'}]
    """
    with _LOCK:
        data = _load(_bank_path())
    return [{"id": q["id"], "content": q["content"]} for q in data["questions"]]


if __name__ == "__main__":
    # 自测：用临时题库文件，不碰真实的 data/questions.json，也不联网。
    # 用法：python question_bank.py
    import shutil
    import subprocess
    import sys

    temp_dir = tempfile.mkdtemp(prefix="qbank-selftest-")
    os.environ["QUESTION_BANK_PATH"] = os.path.join(temp_dir, "questions.json")
    try:
        print("== 1. 空题库应返回 [] ==")
        assert list_questions() == []
        print("  [通过] list_questions() == []")

        print("== 2. 存两道题，编号应不同且从 1 开始 ==")
        first = save_question("求 x² 的导数")
        second = save_question("求 x³ 的导数")
        assert (first, second) == (1, 2), (first, second)
        print("  [通过] 编号为", first, "和", second)

        print("== 3. 按编号读到对应原文 ==")
        assert get_question(2) == {"id": 2, "content": "求 x³ 的导数"}
        assert get_question(1) == {"id": 1, "content": "求 x² 的导数"}
        print("  [通过] 编号 2 ->", get_question(2))

        print("== 4. 列表中两题都在，且按编号排序 ==")
        listed = list_questions()
        assert listed == [
            {"id": 1, "content": "求 x² 的导数"},
            {"id": 2, "content": "求 x³ 的导数"},
        ], listed
        print("  [通过] 列表共", len(listed), "题")

        print("== 5. 不存在的编号应报 QuestionNotFoundError ==")
        try:
            get_question(99)
        except QuestionNotFoundError as error:
            print("  [通过]", error)
        else:
            raise AssertionError("不存在的编号没有报错")

        print("== 6. 空正文应被拒绝 ==")
        for bad in ("", "   ", None):
            try:
                save_question(bad)
            except ValueError:
                continue
            raise AssertionError("空正文居然保存成功：" + repr(bad))
        print("  [通过] 空正文、纯空白、None 均被拒绝")

        print("== 7. 重启后仍能读回（换一个新进程读取同一个题库文件） ==")
        probe = (
            "from question_bank import get_question, list_questions;"
            "q = get_question(2);"
            "items = list_questions();"
            "print(q); print(len(items)); print([x['id'] for x in items])"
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
        assert lines[0] == "{'id': 2, 'content': '求 x³ 的导数'}", lines
        assert lines[1] == "2" and lines[2] == "[1, 2]", lines
        print("  [通过] 新进程读到：", lines[0])
        print("  [通过] 新进程列表：", lines[1], "题，编号", lines[2])

        print("== 8. 新进程继续保存，编号应接着 3 ==")
        probe2 = "from question_bank import save_question; print(save_question('求 x⁴ 的导数'))"
        result2 = subprocess.run(
            [sys.executable, "-c", probe2],
            cwd=str(PROJECT_ROOT),
            env=child_env,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        assert result2.returncode == 0 and result2.stdout.strip() == "3", (result2.stdout, result2.stderr)
        print("  [通过] 新进程保存得到编号 3")

        print("全部自测通过。")
    finally:
        os.environ.pop("QUESTION_BANK_PATH", None)
        shutil.rmtree(temp_dir, ignore_errors=True)
