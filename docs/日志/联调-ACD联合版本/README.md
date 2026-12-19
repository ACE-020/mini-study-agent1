# A-C-D 联合版本 · 联调记录

## 本次合并的内容

以 **C 的 v3 主干**为底，加入 **A** 和 **D** 的分支成果：

| 来源 | 文件 | 说明 |
| --- | --- | --- |
| A 的 `member-a-question-bank` | `question_bank.py` | 本地题库的保存/读取/列表（存 `data/questions.json`） |
| D 的 `member-d-web` | `web.py` | Flask 网页后端：`/`、`/api/questions`、`/api/chat`（监听 8000） |
| C 的 v3 | `main.py`、`prompts.py` | 交互 + `--auto` 自动测试、`check_variant` 客观检查、`TEST_CASES`、系统提示词新增变式题/简洁性规则 |
| 三方一致（未改） | `config.py`、`llm.py`、`conversation_log.py`、`README.md`、`docs/`、`hardware/` | — |

> `data/questions.json` 是联调过程中题库接口写出来的数据（1 条），不是源码。

## 怎么启动网页

```powershell
cd "D:\Our Program\mini-study-agent1-main-ACD"
$env:LLM_API_KEY="sk-..."
python web.py
# 打开 http://127.0.0.1:8000
```

> 依赖：需要 `FLASK` 和 `openai`。系统 Python 之前缺 flask，已安装 Flask 3.1.3。

## 联调测试结果（真实 API）

### 1. `GET /` 与题库接口（A+D 接通）

| 请求 | 结果 |
| --- | --- |
| `GET /` | 200 `Hello World!`（D 的临时主界面，E 的模板还没接入） |
| `GET /api/questions` | 200 `[]`（空题库） |
| `POST /api/questions` `{"content":"求 x^2 的导数"}` | 200 `{"id":1}` |
| `GET /api/questions` | 200 `[{"content":"求 x^2 的导数","id":1}]` |

✅ A 的 `question_bank.save_question/list_questions` 与 D 的路由接通，数据写进 `data/questions.json`。

### 2. `/api/chat` 三轮对话（对照 phase2 第 77 行）

按“讲解 (2x+1)³ 求导 → 再出一道类似的 → 两道题的共同点”连发三轮，**拦截 `complete` 核对真正发给模型的 messages**：

| 轮次 | 实际发给模型的条数 | 角色顺序 | system 数 |
| --- | --- | --- | --- |
| 第 1 轮 | 2 | system, user | 1 ✅ |
| 第 2 轮 | 4 | system, user, assistant, user | 1 ✅ |
| 第 3 轮 | **6** | system, user, assistant, user, assistant, user | **1 ✅** |

✅ **第三次模型请求正好 = 一条 system + 三条 user + 两条 assistant**，系统提示词只加了一次，历史顺序正确。

三轮回复内容：第 1 轮链式法则求解 `f'(x)=6(2x+1)²`；第 2 轮给出的新题 `f(x)=(3x-2)^4`（内层导数=3，能暴露“忽略内层求导”错误）；第 3 轮归纳共同点是链式法则，并点出易错点（漏乘内层导数 2 / 3）。

完整对话与角色序列见 `web-chat-transcript.json`。

## 联调发现的问题

### 🔴 1. 前端若把 system 也传进来，会变成两条 system

按 `phase2.md` 约定“**网页不发送系统提示词**”，E 的前端不应带 system。但 D 的 `web.py` 是：

```python
messages = new_conversation() + data["messages"]
```

**没有防御**。实测：如果 `messages` 里带了一条 `{"role":"system",...}`，发给模型的是 `['system','system','user']` —— 两条 system。

- 现状：正文约定前端不带，所以正常路径没问题（上面三轮测试 system 都只有 1 条）。
- 建议（给 D/E）：`web.py` 处理 `data["messages"]` 时先过滤掉 `role == "system"` 的条目，或前端保证不发送。属联调风险提示，**本次未改 D 的代码**。

### 🟡 2. `GET /` 只是占位 “Hello World!”

D 的模板还没接（E 的 `templates/index.html` 不在 A/D 分支里）。所以本轮是通过 API（`/api/chat`、`/api/questions`）联调的，未走真实页面。

### 🟡 3. 依赖环境

- 联合版本需要 `flask`（D 的网页）与 `openai`（llm）；系统 Python 原本缺 `flask`，本次已 `pip install flask`（3.1.3）。
- 三个分支的 `config.py`/`llm.py` 哈希一致，无冲突。

### ✅ 4. 合并无冲突

A、D、C 三方修改的文件不重叠（A 只加 `question_bank.py`；D 只加 `web.py`；C 改 `main.py`/`prompts.py`），合并时没有冲突。
