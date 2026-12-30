# 中文写手 · Chinese Writer Skill

把中文改稿、接话和创作做成一个可选工具，给常规 API 模型使用。先确定谁在对谁说什么，再决定哪些话完全可以不说。正文顺畅时允许保留原稿。

> 张老师接过了优秀班主任的奖状。他跟主持人借了支笔，把班级从三班改成了四班。

这是本地改稿版的一次实际输出。原稿开头还写了「夜幕降临，奖杯折射着梦想的光泽。站在梦想的光泽中，」。换了班名这件事本身就值得读，停在这里也可以。

**本仓库按 MIT 许可发布 Skill、调用脚本和测试。** 没有模型时可以直接读 [SKILL.md](skills/chinese-writer/SKILL.md)，也可以在离线状态下生成提示交给自己的模型。单独运行模型可按下表选择一个版本。

## 四个中文写手模型

每个文件约 5.68 GB，是合并后的 Qwen3.5-9B Base 文本权重，量化格式为 Q4_K_M。两个平台提供相同文件，任选一处下载。权重采用 Apache-2.0 许可。

| 版本 | 适合的任务 | 魔搭社区 | Hugging Face |
| --- | --- | --- | --- |
| Dialogue | 接一句人物对白 | [下载 GGUF](https://modelscope.cn/models/dy12021/Qwen3.5-9B-Writer-Dialogue-Q4_K_M-GGUF/resolve/master/Qwen3.5-9B-Writer-Dialogue-Q4_K_M.gguf) · [用法](https://modelscope.cn/models/dy12021/Qwen3.5-9B-Writer-Dialogue-Q4_K_M-GGUF) | [下载 GGUF](https://huggingface.co/dy12021/Qwen3.5-9B-Writer-Dialogue-Q4_K_M-GGUF/resolve/main/Qwen3.5-9B-Writer-Dialogue-Q4_K_M.gguf) · [用法](https://huggingface.co/dy12021/Qwen3.5-9B-Writer-Dialogue-Q4_K_M-GGUF) |
| Social | 回复评论或群聊 | [下载 GGUF](https://modelscope.cn/models/dy12021/Qwen3.5-9B-Writer-Social-Q4_K_M-GGUF/resolve/master/Qwen3.5-9B-Writer-Social-Q4_K_M.gguf) · [用法](https://modelscope.cn/models/dy12021/Qwen3.5-9B-Writer-Social-Q4_K_M-GGUF) | [下载 GGUF](https://huggingface.co/dy12021/Qwen3.5-9B-Writer-Social-Q4_K_M-GGUF/resolve/main/Qwen3.5-9B-Writer-Social-Q4_K_M.gguf) · [用法](https://huggingface.co/dy12021/Qwen3.5-9B-Writer-Social-Q4_K_M-GGUF) |
| Author | 按题创作与续写 | [下载 GGUF](https://modelscope.cn/models/dy12021/Qwen3.5-9B-Writer-Author-Q4_K_M-GGUF/resolve/master/Qwen3.5-9B-Writer-Author-Q4_K_M.gguf) · [用法](https://modelscope.cn/models/dy12021/Qwen3.5-9B-Writer-Author-Q4_K_M-GGUF) | [下载 GGUF](https://huggingface.co/dy12021/Qwen3.5-9B-Writer-Author-Q4_K_M-GGUF/resolve/main/Qwen3.5-9B-Writer-Author-Q4_K_M.gguf) · [用法](https://huggingface.co/dy12021/Qwen3.5-9B-Writer-Author-Q4_K_M-GGUF) |
| Revision | 整篇改稿 | [下载 GGUF](https://modelscope.cn/models/dy12021/Qwen3.5-9B-Writer-Revision-Q4_K_M-GGUF/resolve/master/Qwen3.5-9B-Writer-Revision-Q4_K_M.gguf) · [用法](https://modelscope.cn/models/dy12021/Qwen3.5-9B-Writer-Revision-Q4_K_M-GGUF) | [下载 GGUF](https://huggingface.co/dy12021/Qwen3.5-9B-Writer-Revision-Q4_K_M-GGUF/resolve/main/Qwen3.5-9B-Writer-Revision-Q4_K_M.gguf) · [用法](https://huggingface.co/dy12021/Qwen3.5-9B-Writer-Revision-Q4_K_M-GGUF) |

**直接试用**　从对应模型页再下载 `request.json`，按该页示例启动 llama.cpp，向 `/v1/chat/completions` 发送请求。每份模型卡都给出了实测输出、局限和 SHA-256。可用 `Get-FileHash 文件名.gguf` 校验下载。

**接入 Skill**　四个 GGUF 可独立推理。下文的 Skill 客户端还需要兼容 `/v1/express` 的 Writer 服务。单独启动 llama-server 不包含路由、候选筛选和原意保护。此仓库不分发服务端或训练语料。

## 两分钟试用

脚本使用 Python 3.11 标准库。在仓库根目录用 PowerShell 7 操作。先试一个没有网络请求的例子。

```powershell
$cli = './skills/chinese-writer/scripts/writer.py'
'{"scene":"评论","request":"猫咖面试过了，猫对我过敏。替猫问问算不算工伤。"}' | python $cli prompt
```

返回的 `messages` 交给宿主 API。脚本本身没有生成正文，返回中会标记 `local_model_called: false`。把文字交给外部 API 前，请确认素材可以提供给该服务。

如果已部署本地 Writer，可以直接试改稿。

```powershell
python $cli health
'{"mode":"edit","scene":"小说","draft":"夜幕降临，奖杯折射着梦想的光泽。站在梦想的光泽中，张老师接过了优秀班主任的奖状。他跟主持人借了支笔，把班级从三班改成了四班。"}' | python $cli run
```

默认只连 `http://127.0.0.1:8790`，使用 `GET /health` 和 `POST /v1/express`。普通聊天补全地址不能直接替代该服务。只传所需正文和相关几轮对话。服务不可用时保留初稿。

## 安装到 Codex

在技能目录尚不存在时，复制整个 `skills/chinese-writer` 子目录。已安装同名版本时先检查本地变更。示例使用默认用户目录。

```powershell
$dst = Join-Path $HOME '.codex/skills/chinese-writer'
if (Test-Path -LiteralPath $dst) { throw '已有同名 Skill，请检查版本' }
New-Item -ItemType Directory -Path (Split-Path $dst) -Force | Out-Null
Copy-Item -LiteralPath './skills/chinese-writer' -Destination $dst -Recurse
```

新会话中可说「用 $chinese-writer 帮我改这则通知。日期和条件别变，重复的话可以整句删」。也可以只使用客户端。

## 接常规 API

1. 宿主准备好场景、用户任务和需要的对话历史。调用 `prepare` 生成系统指令、任务和工具定义。默认只开放改稿。
2. 上游直接作答时复核原文。返回工具请求时，宿主只接收一次完整调用，把它和自己保存的上下文交给 `dispatch`。
3. 核对主语、条件、否定、时间、承诺和上下句指代。工具只提建议，不发送消息或更改原始记录。 对于 `keep` 指定的姓名、日期等逐字片段，客户端会在提交前校验原稿，编辑结束后复核片段字面出现次数，失败即保留原稿。

```powershell
'{"scene":"工作","request":"周四才确认。附件先别发。"}' | python $cli prepare --protocol chat --allow edit
'{"context":{"scene":"工作","request":"周四才确认。附件先别发。"},"call":{"type":"tool_use","name":"edit_chinese","input":{"draft":"周四才确认。附件先别发。"}}}' | python $cli dispatch --allow edit
```

第二条演示 Messages 格式的一次本地调用。实际应使用对应协议返回的完成项。Chat Completions 传单个 `tool_calls` 元素，Responses 传 `function_call` 项，Messages 传 `tool_use` 项。用 `--protocol chat`、`responses` 或 `messages` 匹配提供方。详见 [调用协议和 Python 示例](skills/chinese-writer/references/bridge.md)。

## 效果和边界

[小样本实验](RESULTS.md)里，48 个任务中，上游直接写有 14 条被开发助手评为可直接用，自行选择调用时为 18 条。逐场景看，角色对白有进步，群聊和网上接梗反而退步。优先让宿主想好要表达的内容。事实性正文要逐句检查，网络玩笑建议自己先想一个角度。

```sh
python -m unittest discover -s tests -v
```

[MIT License](LICENSE) 只适用于本仓库随附内容。
