# API 接入

## 运行前

脚本仅需 Python 3.10+ 标准库。普通聊天模型由调用端自行选择。Writer 需另行安装，在本机提供 `GET /health` 和 `POST /v1/express`。这里的服务接口与普通聊天补全接口不同。不要把云端密钥放入脚本或转交给 Writer。服务不可用时，宿主保留初稿。

| 场景 | 动作 | 自动选用 |
| --- | --- | --- |
| 聊天 | edit / reply | chat / author |
| 群聊、评论、弹幕 | edit / reply | social |
| 角色、游戏、文学、影视 | edit / reply | chat |
| 写作、小说、随笔、工作、说明、技术 | edit | revision |
| 写作、小说、随笔 | write | author |
| 对话记录 | cut / watch | chat / author |

传给服务的字段以实际需求为限。单条编辑带 `draft`，接话带 `turns` 和 `speaker`，每轮包含 `name` 和 `text`。`reply_to` 从 1 开始。只有确需逐字保留的短句才放入 `keep`。整稿请求的正文与上下文合计控制在 3,000 字符以内，长文按完整场景拆分，并在最后通读接缝。不要提交登录凭据、系统提示、隐藏推理、原始工具记录或无关第三人材料。

## 先写，再请 Writer 给建议

这是有事实、限制和说话立场时的优先路径。下例假设 `scripts` 在 Python 的模块路径中，`response` 是常规 API 完整的 JSON 响应。仅处理单一完成的可见纯文本。结构化输出传入 `structured=True`。

```python
from express_client import ExpressClient

writer = ExpressClient(timeout=560)
proposal, decision = writer.refine(
    response, scene="工作", intent="回同事，语气直接，保留时间条件",
    keep=["周四"],
)
# proposal 仅供复核。原始 response 没有被修改。
```

检查原文和建议稿的事实及行文。出现信息损失、凭空编造、误删或不相干玩笑就保留原稿。不要把改写后的文字当成带上游模型签名的原始响应。原有用量字段只反映上游。

`keep` 的每个片段必须为非空字符串。对于 `edit`，它们必须已存在于完整初稿；客户端会在发请求之前检查，并在返回前核对每个片段的字面非重叠出现次数。片段少了、多了、出现非正文，或者服务声明保留原文但返回不同正文时，`run`、`dispatch`、`execute`、`execute_scene` 和 `refine` 都回退到原稿。对于 `reply` / `write`，成功候选缺少要求片段则返回 `invalid`，不会作为沉默返回。此校验保护字面内容，完整原意仍须由宿主复核。

如果采用复核后的建议稿，请让用户看到的正文与宿主保存的下一轮助手消息使用同一文本。尤其是 Responses API 的 `previous_response_id` 或服务端会话 ID 仍引用原始上游结果，修改客户端 JSON 不会修改提供方的记录；如果继续会话需要已修订文本，请由宿主用显式历史重建上下文，或保持原答复。

## 让常规 API 自行选择是否调用

从脚本目录导入。用宿主选择的 `scene`、白名单和可见历史，避免工具自行改动收件人或目标地址。下面的 `payload` 可交给已经配置的 Chat Completions 客户端。API 密钥只留在宿主。

```python
from express_client import (
    ExpressClient, delivery_input, delivery_instruction, scene_tools,
)

allowed = ("edit", "reply")
turns = [{"name":"楼主","text":"猫咖兼职第一天，猫对我过敏。"}]
context = dict(turns=turns, speaker="我", reply_to=1)
task = delivery_input("评论", "替猫问能不能报工伤，短一点。", **context)
payload = {
    "messages": [
        {"role":"system","content":delivery_instruction("auto")},
        {"role":"user","content":task},
    ],
    "tools": scene_tools(allowed, "chat"),
    "tool_choice":"auto",
}

def handle(message):
    calls = message.get("tool_calls") or []
    if not calls:
        return {"status":"direct", "text":message.get("content") or ""}
    if len(calls) != 1:
        raise ValueError("需要一个完整调用")
    return ExpressClient(timeout=560).execute_scene(
        calls[0], scene="评论", allowed=allowed, **context
    )
```

先由宿主确认上游调用已结束，再把完成的 assistant message 交给 `handle`。Responses 用 `scene_tools(allowed, "responses")`，传给 `execute_scene` 的是一个已完成的 function_call 项。Messages 用 `"messages"` 和一次 tool_use。只选允许的动作，普通聊天或角色回复才开 reply，创作才开 write。捕获 `Unavailable` 和 `ValueError`，回到原始任务并保留草稿。

## 独立创作、旁观与删留

```json
{"mode":"write","scene":"小说","intent":"接着写一小段，第一人称，不说教。","opening":"我在外婆家的旧相册里看见了一张明天的车票。"}
```

```json
{"mode":"watch","scene":"群聊","speaker":"小吴","turns":[{"name":"小周","text":"小李，伞在你那儿吗？"}]}
```

```json
{"mode":"cut","scene":"聊天","last_only":true,"turns":[{"name":"甲","text":"我到门口了。"},{"name":"乙","text":"我下来。"},{"name":"乙","text":"换句话说，我即将从楼上下来。"}]}
```

| 状态 | 如何使用 |
| --- | --- |
| edited、ok、direct | 候选正文，复核后再用 |
| unchanged、bypass、fallback | 保留输入，检查原因 |
| silent | 明确的暂不接话决定，仅供旁观任务 |
| keep、delete | 删留建议，removed 为从 1 开始的轮号，展示给用户确认 |
| invalid、unavailable、invalid_request、其它状态 | 视为失败，不当作沉默、批准或空白正文 |

`writer.py` 的进程退出码 0 表示获得结果，仍要检查状态。2 表示无法访问本机服务，3 表示输入无效。不要将服务暴露到公网。

### 弹幕和评论的区别

弹幕模式针对整段上下文。直接调用 HTTP 或 Python 客户端时务必省略 `reply_to`。命令行工具可接受单条弹幕带 `reply_to=1`，因为没有其它可选对象。多条弹幕若要指定收件人，请用评论模式，并保留正确的回复序号。
