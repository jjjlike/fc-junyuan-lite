# 混元 Lite 对话程序 — 框架文档

> **最后更新**：2026-06-16  
> **维护约定**：项目代码发生任何改动（新增模块、修改 API、调整配置等），必须同步更新本文档。

---

## 目录

- [1. 项目背景与目标](#1-项目背景与目标)
- [2. 系统架构设计](#2-系统架构设计)
- [3. 目录结构说明](#3-目录结构说明)
- [4. 核心模块功能与依赖关系](#4-核心模块功能与依赖关系)
  - [4.1 chat_cli.py — 主对话模块](#41-chat_clipy--主对话模块)
  - [4.2 count_desktop_pdf.py — 桌面 PDF 统计工具](#42-count_desktop_pdfpy--桌面-pdf-统计工具)
  - [4.3 模块依赖图](#43-模块依赖图)
- [5. 关键算法与数据流](#5-关键算法与数据流)
  - [5.1 对话主循环数据流](#51-对话主循环数据流)
  - [5.2 API 密钥获取流程](#52-api-密钥获取流程)
  - [5.3 HTTP 错误码决策树](#53-http-错误码决策树)
  - [5.4 上下文窗口管理策略](#54-上下文窗口管理策略)
  - [5.5 Function Call 完整生命周期（已实现）](#55-function-call-完整生命周期已实现)
  - [5.6 call_hunyuan 内部工具调用循环（新增）](#56-call_hunyuan-内部工具调用循环新增)
- [6. API 接口定义](#6-api-接口定义)
  - [6.1 混元 Lite Chat Completions API](#61-混元-lite-chat-completions-api)
  - [6.2 内部函数接口](#62-内部函数接口)
  - [6.3 已注册 Function Call 工具](#63-已注册-function-call-工具)
- [7. 部署配置](#7-部署配置)
  - [7.1 运行环境要求](#71-运行环境要求)
  - [7.2 环境变量配置](#72-环境变量配置)
  - [7.3 依赖安装](#73-依赖安装)
  - [7.4 启动方式](#74-启动方式)
- [8. 附录](#8-附录)
  - [8.1 常见问题排查](#81-常见问题排查)
  - [8.2 变更记录](#82-变更记录)

---

## 1. 项目背景与目标

### 背景

本项目是一个轻量级的 AI 对话命令行工具，基于腾讯混元 Lite 大模型（`hunyuan-lite`）提供交互式对话能力。

### 目标

| 目标 | 说明 |
|------|------|
| **简单可运行** | 零配置依赖，启动即用 |
| **多轮对话** | 自动维护对话上下文，支持连贯的多轮交互 |
| **跨 Windows 会话** | 密钥通过系统环境变量持久化（`setx`），新终端会话自动读取 |
| **健壮错误处理** | 覆盖网络异常、鉴权失败、速率限制等场景 |
| **UTF-8 中文友好** | Windows 命令行下强制 UTF-8 编码，杜绝乱码 |
| **Function Call 已集成** | 模型可自动调用本地函数（如统计桌面 PDF），结果回传 AI 生成自然语言回复 |

---

## 2. 系统架构设计

```
┌───────────────────────────────────────────────────────────┐
│                      chat_cli.py                          │
│                                                           │
│  ┌──────────┐   ┌──────────┐   ┌──────────────────────┐  │
│  │  get_api  │   │  build_  │   │   call_hunyuan()     │  │
│  │  _key()   │   │  payload │   │                      │  │
│  │           │   │  ()      │   │  ┌────────────────┐  │  │
│  │ 环境变量  │   │          │   │  │ 工具调用循环     │  │  │
│  │ + 注册表  │   │ 构造     │   │  │ ──▶ API请求    │──┼──┼──▶ 腾讯混元 API
│  │ 双重读取  │   │ JSON     │   │  │ ──▶ tool_calls?│  │  │
│  └──────────┘   │ + tools  │   │  │ ──▶ 本地执行    │  │  │
│                  └──────────┘   │  │ ──▶ 回传结果    │  │  │
│                                 │  └────────────────┘  │  │
│  ┌──────────────────────┐      └──────────────────────┘  │
│  │ _execute_one_tool    │                                 │
│  │ _call()    派发器    │   TOOLS[]          ── JSON     │
│  │                      │   FUNCTION_MAP{}   ── Schema   │
│  └──────────┬───────────┘                                 │
│             │ import                                       │
│             ▼                                              │
│  ┌──────────────────┐                                      │
│  │ count_desktop_   │  被 FC 调用的函数模块                  │
│  │ pdf.py           │  返回格式化字符串                      │
│  └──────────────────┘                                      │
│                                                           │
│  ┌──────────────────────────────────────────────────────┐ │
│  │              chat_loop() 对话主循环                   │ │
│  │  messages[] ──▶ user 输入 ──▶ API 调用 ──▶ 回显      │ │
│  │  上下文裁剪（>20轮）      异常恢复（pop回滚）          │ │
│  │  FC 往返对 chat_loop 透明                             │ │
│  └──────────────────────────────────────────────────────┘ │
└───────────────────────────────────────────────────────────┘
```

### 架构特点

- **单进程 CLI 架构**：无服务端 / 无数据库 / 无多线程
- **请求-响应模式**：每次用户输入触发一次或多次（含 FC）同步 HTTP 请求
- **状态全在内存**：`messages` 列表承载全部对话上下文（含 tool 角色消息），进程退出即销毁
- **外部依赖仅 `requests`**：用于 HTTP 通信
- **FC 注册机制**：`TOOLS` 定义 JSON Schema → `FUNCTION_MAP` 映射执行体 → `_execute_one_tool_call` 派发

---

## 3. 目录结构说明

```
fc-junyuan-lite/                  # 项目根目录
├── FRAMEWORK.md                  # 【本文档】框架文档
├── chat_cli.py                   # 核心模块：混元 AI 对话 CLI（支持 FC）
│   ├── get_api_key()             #    - API 密钥获取（环境变量 + 注册表）
│   ├── build_payload()           #    - 请求体构建（含 tools 字段）
│   ├── _execute_one_tool_call()  #    - FC 派发器：解析并执行工具调用
│   ├── call_hunyuan()            #    - API 调用 + 工具调用往返循环
│   ├── print_banner()            #    - 欢迎横幅（列出已注册函数）
│   ├── chat_loop()               #    - 交互式对话主循环
│   ├── main()                    #    - 程序入口
│   ├── TOOLS[]                   #    - FC 工具 JSON Schema 定义
│   ├── FUNCTION_MAP{}            #    - 函数名 → 可调用对象映射
│   └── MAX_TOOL_ROUNDS           #    - 工具调用最大往返次数（5）
├── count_desktop_pdf.py          # FC 函数模块：Windows 桌面 PDF 文件统计
│   └── count_pdf_on_desktop()    #    - 返回格式化统计字符串（供 FC 调用）
└── .codebuddy/                   # IDE 辅助目录（非项目代码）
    └── memory/                   # 工作记忆存储
```

> **说明**：本项目当前不涉及数据库，无 `migrations/`、`models/` 等目录。

---

## 4. 核心模块功能与依赖关系

### 4.1 chat_cli.py — 主对话模块

**文件路径**：`chat_cli.py`  
**代码行数**：350 行（含 FC 实现）  
**职责**：混元 Lite AI 对话的命令行入口，支持 Function Call

#### 模块常量

| 常量 | 值 | 说明 |
|------|-----|------|
| `API_BASE_URL` | `https://api.hunyuan.cloud.tencent.com/v1/chat/completions` | 混元 Chat API 端点 |
| `MODEL_NAME` | `hunyuan-lite` | 模型名称 |
| `EXIT_COMMANDS` | `{"exit", "quit", "q"}` | 退出指令集合 |
| `CONNECT_TIMEOUT` | `15` 秒 | TCP 连接超时 |
| `READ_TIMEOUT` | `60` 秒 | 响应读取超时 |
| `ENV_KEY_NAME` | `hunyuan-lite-key` | 密钥环境变量名 |
| `MAX_TOOL_ROUNDS` | `5` | FC 最大往返次数，防死循环 |
| `TOOLS` | `list[dict]` | FC 工具 JSON Schema 定义数组 |
| `FUNCTION_MAP` | `dict` | 函数名 → 可调用对象的映射表 |

#### 函数详解

##### get_api_key()

```
签名：get_api_key() -> Optional[str]
```

**逻辑流程**：

1. 尝试从进程环境变量 `os.environ["hunyuan-lite-key"]` 读取密钥
2. 若未找到且为 Windows 平台，回退读取注册表 `HKEY_CURRENT_USER\Environment` 下同名键值
3. 两者都未找到则打印帮助提示并返回 `None`

**设计意图**：`setx` 在 Windows 下设置的用户级环境变量不会反映到当前进程的 `os.environ`，但会写入注册表。注册表回退机制确保新终端能自动读取。

```python
# 使用示例
api_key = get_api_key()
if api_key is None:
    sys.exit(1)
```

##### build_payload()

```
签名：build_payload(messages: list[dict]) -> dict
```

构造符合混元 API 规范的请求体，**内置携带 `TOOLS` 定义**，让模型每次请求都知晓可调用函数。

```python
# 输入
messages = [{"role": "user", "content": "桌面上有多少PDF文件？"}]

# 输出（实际请求体）
{
    "model": "hunyuan-lite",
    "messages": [{"role": "user", "content": "桌面上有多少PDF文件？"}],
    "stream": False,
    "tools": [
        {
            "type": "function",
            "function": {
                "name": "count_pdf_on_desktop",
                "description": "统计当前用户 Windows 桌面上的 PDF 文件数量和文件名列表...",
                "parameters": {"type": "object", "properties": {}, "required": []}
            }
        }
    ]
}
```

##### _execute_one_tool_call()

```
签名：_execute_one_tool_call(tool_call: dict) -> str
```

**Function Call 派发器**，负责执行模型请求的单个工具调用。这是一个内部函数，由 `call_hunyuan()` 在处理 `tool_calls` 时调用。

**处理步骤**：
1. 从 `tool_call["function"]` 中提取函数名和参数 JSON 字符串
2. 解析参数 JSON（处理 `JSONDecodeError`）
3. 从 `FUNCTION_MAP` 中查找对应函数（处理未知函数）
4. 执行函数并捕获异常
5. 打印 `[工具调用]` 日志
6. 返回执行结果字符串

```python
# 输入：API 返回的 tool_call 对象
tool_call = {
    "id": "call_abc123",
    "function": {"name": "count_pdf_on_desktop", "arguments": "{}"}
}

# 输出：函数执行的字符串结果
result = _execute_one_tool_call(tool_call)
# → "桌面路径: C:\\Users\\...\\Desktop\nPDF 文件数量: 3\n\n文件列表:\n  report.pdf\n  ..."
```

##### call_hunyuan()

```
签名：call_hunyuan(messages: list[dict], api_key: str) -> Optional[str]
```

**核心职责**：发起 HTTP POST 请求到混元 API，**内部封装完整的 Function Call 往返循环**。

**内部循环流程**（最多 `MAX_TOOL_ROUNDS` 轮）：

```
┌─ for _ in range(MAX_TOOL_ROUNDS):
│    ① 发送 POST 请求（携带 tools 定义）
│    ② 错误检查（HTTP 状态码 / 网络异常 → 回滚 → return None）
│    ③ 解析响应 JSON
│    ④ 判断 finish_reason:
│       ├── "tool_calls":
│       │      • 将 assistant 的 tool_calls 消息追加到 messages
│       │      • 逐个执行 _execute_one_tool_call()
│       │      • 将 tool 结果消息追加到 messages
│       │      • continue（回到①，把结果发回模型）
│       └── "stop" 或其他:
│              • 提取 content 返回
└─ 超出轮次 → 回滚 → return None
```

**回滚机制**：`original_length` 记录进入函数时 `messages` 的长度。若任何环节（网络异常、解析失败、超出轮次）失败，通过 `del messages[original_length:]` 回滚本轮产生的所有中间消息（assistant tool_call 消息 + tool 结果消息），保持上下文洁净。

**错误处理矩阵**（与之前一致，增加 tool_calls 异常分支）：

| 场景 | 处理方式 | 返回值 |
|------|----------|--------|
| HTTP 401 | 提示密钥无效，回滚 | `None` |
| HTTP 429 | 提示速率限制，回滚 | `None` |
| HTTP 5xx | 提示服务端错误，回滚 | `None` |
| HTTP 其他非 200 | 打印响应详情，回滚 | `None` |
| 连接超时 | 提示检查网络，回滚 | `None` |
| 读取超时 | 提示重试，回滚 | `None` |
| 连接错误 | 提示检查网络/URL，回滚 | `None` |
| JSON 解析失败 | 打印原始响应，回滚 | `None` |
| finish_reason=tool_calls 无数据 | 打印错误，回滚 | `None` |
| AI 返回空 content | 打印错误，回滚 | `None` |
| FC 超出最大轮次 | 打印错误，回滚 | `None` |
| 成功（直接文本回复） | 返回 content | `str` |
| 成功（经 FC 后获得文本回复） | 返回 content | `str` |

```python
# 使用示例（chat_loop 中调用，FC 处理对调用者透明）
reply = call_hunyuan(messages, api_key)
if reply is not None:
    print(reply)
```

##### chat_loop()

```
签名：chat_loop(api_key: str) -> None
```

**交互式对话主循环**，维护 `messages` 列表作为完整对话上下文：

1. 读取用户输入（处理 `EOFError` / `KeyboardInterrupt`）
2. 过滤退出指令（`exit` / `quit` / `q`，不区分大小写）
3. 空输入直接跳过
4. 将用户消息 `append` 到 `messages`
5. 调用 `call_hunyuan()` 发送整个 `messages`（FC 往返在内部完成）
6. 成功时将最终 AI 回复 `append` 到 `messages`
7. 失败时 `pop()` 刚追加的用户消息（防止污染上下文）
8. 超过 20 轮时裁剪至最近 20 轮

> **FC 透明性**：`chat_loop` 不需要感知 Function Call。模型触发工具调用时，`call_hunyuan` 内部自动将 assistant 的 `tool_calls` 消息和 `tool` 结果消息写入 `messages`，最终只返回 AI 的自然语言回复文本。

```python
# 上下文回滚：API 失败时不保存用户输入
messages.append({"role": "user", "content": user_input})  # 先追加
reply = call_hunyuan(messages, api_key)
if reply is None:
    messages.pop()  # 失败则回滚
```

### 4.2 count_desktop_pdf.py — 桌面 PDF 统计工具（FC 函数模块）

**文件路径**：`count_desktop_pdf.py`  
**代码行数**：42 行  
**职责**：统计当前用户 Windows 桌面上的 `.pdf` 文件数量并列出文件名。**同时作为 Function Call 的可调用函数**。

#### count_pdf_on_desktop()

```
签名：count_pdf_on_desktop() -> str
```

**逻辑流程**：

1. 通过 `os.environ['USERPROFILE']` 拼接桌面路径
2. 使用 `glob` 分别匹配 `*.pdf` 和 `*.PDF`（Windows 下不区分大小写，但 glob 区分）
3. `set()` 去重
4. 构建并返回格式化统计字符串（**不再 print，改为 return**）

**返回值示例**：

```
桌面路径: C:\Users\xxx\Desktop
PDF 文件数量: 3

文件列表:
  report.pdf
  contract.pdf
  笔记.PDF
```

> **注意**：此脚本仅适用于 Windows 平台（依赖 `USERPROFILE` 环境变量）。既可作为独立脚本运行（`python count_desktop_pdf.py`），也可被 `chat_cli.py` 导入供 FC 使用。

### 4.3 模块依赖图

```
chat_cli.py
  ├── count_desktop_pdf (from count_desktop_pdf)  ← 【新增】FC 函数依赖
  ├── os          (标准库：环境变量)
  ├── sys         (标准库：退出码、平台检测、stdout 编码)
  ├── io          (标准库：UTF-8 流包装)
  ├── json        (标准库：请求/响应序列化、FC 参数解析)
  ├── requests    (第三方：HTTP 客户端)
  └── winreg      (标准库：Windows 注册表读取，仅 win32)

count_desktop_pdf.py
  ├── os          (标准库：路径操作)
  └── glob        (标准库：文件模式匹配)
```

`chat_cli.py` 现通过 `from count_desktop_pdf import count_pdf_on_desktop` 依赖 `count_desktop_pdf.py`，构成 FC 链路。

---

## 5. 关键算法与数据流

### 5.1 对话主循环数据流

```
┌─────────────────────────────────────────────────────────────┐
│  START                                                      │
│    │                                                        │
│    ▼                                                        │
│  messages = []          ◄── 空的对话历史                     │
│    │                                                        │
│    ▼                                                        │
│  ┌─────────────┐                                            │
│  │ 读取用户输入  │◄────── 循环入口                            │
│  └──────┬──────┘                                            │
│         │                                                    │
│    ┌────▼────┐                                               │
│    │ 空输入？  │── 是 ──▶ continue                           │
│    └────┬────┘                                               │
│         │ 否                                                 │
│    ┌────▼────┐                                               │
│    │ 退出指令？│── 是 ──▶ break ──▶ END                      │
│    └────┬────┘                                               │
│         │ 否                                                 │
│         ▼                                                    │
│  messages.append({"role":"user",...})                        │
│         │                                                    │
│         ▼                                                    │
│  reply = call_hunyuan(messages, api_key)                     │
│         │                                                    │
│    ┌────▼────┐                                               │
│    │reply=None│── 是 ──▶ messages.pop() ──▶ continue         │
│    └────┬────┘   (API失败回滚)                                │
│         │ 否                                                 │
│         ▼                                                    │
│  print(reply)                                                │
│  messages.append({"role":"assistant",...})                   │
│         │                                                    │
│    ┌────▼────┐                                               │
│    │len > 40? │── 是 ──▶ messages = messages[-40:]           │
│    └────┬────┘   (裁剪上下文)                                 │
│         │ 否                                                 │
│         └──── continue ──▶ 循环入口                           │
└─────────────────────────────────────────────────────────────┘
```

### 5.2 API 密钥获取流程

```
┌─────────────────────┐
│ os.environ 有值？    │── 是 ──▶ 返回密钥
└────────┬────────────┘
         │ 否
         ▼
┌─────────────────────┐
│ 当前是 Windows？     │── 否 ──▶ 打印错误 ──▶ 返回 None
└────────┬────────────┘
         │ 是
         ▼
┌─────────────────────────────┐
│ 注册表 HKCU\Environment      │
│ 读取 hunyuan-lite-key        │── 成功 ──▶ 返回密钥
└────────┬────────────────────┘
         │ 失败
         ▼
   打印帮助提示 → 返回 None
```

### 5.3 HTTP 错误码决策树

```
HTTP 响应状态码
├── 200 OK         → 解析 JSON，提取 content 返回
├── 401 Unauthorized → 提示"密钥无效" → None
├── 429 Too Many    → 提示"速率限制" → None
├── 5xx Server Error → 提示"服务端错误" → None
└── 其他            → 打印完整错误详情 → None
```

### 5.4 上下文窗口管理策略

| 项 | 说明 |
|----|------|
| 策略 | 简单滑动窗口 |
| 阈值 | 20 轮对话 = 40 条消息（`MAX_ROUNDS * 2`） |
| 裁剪方式 | 保留最近 20 轮（`messages[-(MAX_ROUNDS * 2):]`） |
| 用户感知 | 裁剪后打印提示信息 |
| 局限性 | 未精确计算 token 数，仅按消息条数估算 |

### 5.5 Function Call 完整生命周期（已实现）

```
┌─────────────────────────────────────────────────────────────────┐
│  FC 注册（代码编写时，一次性）                                    │
│                                                                 │
│  ① TOOLS[] 定义 JSON Schema                                      │
│     ↓                                                           │
│  ② FUNCTION_MAP{} 建立 name → callable 映射                      │
│     ↓                                                           │
│  ③ build_payload() 每次请求自动注入 tools 字段                    │
└─────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────┐
│  FC 运行时（每次可能触发）                                        │
│                                                                 │
│  ④ 模型推理：用户意图是否需要调用工具？                            │
│         │                                                       │
│    ┌────┴────────┐                                              │
│    │ 需要调用      │  → finish_reason="tool_calls"               │
│    │               │    返回 function.name + arguments            │
│    └────┬────────┘                                              │
│         ↓                                                       │
│  ⑤ _execute_one_tool_call() 派发执行                             │
│     • json.loads(arguments) → 解析参数                            │
│     • FUNCTION_MAP[name](**args) → 执行函数                       │
│     • catch 所有异常，返回错误字符串（不让 None 进入 messages）      │
│         ↓                                                       │
│  ⑥ 追加 assistant(tool_calls) 消息 + tool(result) 消息到 messages  │
│         ↓                                                       │
│  ⑦ 重新发送请求，模型读取 tool 结果生成自然语言回复                  │
│     → finish_reason="stop" → 返回 content                        │
│                                                                 │
│    ┌────┴────────┐                                              │
│    │ 不需要调用    │  → finish_reason="stop"                      │
│    │               │    直接返回 content                          │
│    └─────────────┘                                              │
└─────────────────────────────────────────────────────────────────┘
```

**关键设计细节**：

| 项目 | 决策 | 原因 |
|------|------|------|
| FC 往返循环在 `call_hunyuan` 内部 | 对 `chat_loop` 透明 | 上层无需关心工具调用细节 |
| `_execute_one_tool_call` 始终返回字符串 | 杜绝 `None` 进入 messages | `role="tool"` 的 `content` 必须是有效字符串 |
| `original_length` 回滚机制 | 失败时清理中间消息 | 避免残留在 messages 中污染后续对话 |
| `MAX_TOOL_ROUNDS = 5` | 限制最大往返次数 | 防止模型反复调用工具或推理死循环 |

### 5.6 call_hunyuan 内部工具调用循环（新增）

```
call_hunyuan(messages, api_key)
│
├── original_length = len(messages)  ← 快照，用于失败回滚
│
├── for round in range(MAX_TOOL_ROUNDS):
│   │
│   ├── ① POST 请求 ──▶ 网络错误？ → del messages[original_length:] → return None
│   │
│   ├── ② HTTP 状态码检查 ──▶ 非 200？ → del + 打印错误 → return None
│   │
│   ├── ③ JSON 解析 ──▶ 失败？ → del → return None
│   │
│   └── ④ finish_reason 分支：
│       │
│       ├── "tool_calls":
│       │   ├── messages.append(assistant_tool_call_msg)
│       │   ├── for each tool_call:
│       │   │       result = _execute_one_tool_call(tc)
│       │   │       messages.append({"role":"tool", "tool_call_id":tc.id, "content":result})
│       │   └── continue  ← 回到循环顶部，带结果继续对话
│       │
│       └── 其他 (文本回复):
│           ├── content 不为空？ → return content  ← 成功出口
│           └── content 为空？ → del → return None
│
└── 超出 MAX_TOOL_ROUNDS → del → return None
```

---

## 6. API 接口定义

### 6.1 混元 Lite Chat Completions API

#### 基本信息

| 项目 | 值 |
|------|-----|
| **端点** | `POST https://api.hunyuan.cloud.tencent.com/v1/chat/completions` |
| **认证方式** | Bearer Token（`Authorization: Bearer <api_key>`） |
| **Content-Type** | `application/json` |
| **协议兼容** | OpenAI Chat Completions API 格式 |

#### 请求格式

```json
{
    "model": "hunyuan-lite",
    "messages": [
        {
            "role": "user|assistant|system|tool",
            "content": "消息文本内容"
        }
    ],
    "stream": false
}
```

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `model` | string | 是 | 模型名称，固定 `hunyuan-lite` |
| `messages` | array | 是 | 对话消息列表 |
| `messages[].role` | string | 是 | 角色：`system` / `user` / `assistant` / `tool` |
| `messages[].content` | string | 是 | 消息正文 |
| `stream` | boolean | 是 | 是否流式返回，当前固定 `false` |

#### 成功响应

```json
{
    "id": "chatcmpl-xxx",
    "object": "chat.completion",
    "created": 1718540000,
    "model": "hunyuan-lite",
    "choices": [
        {
            "index": 0,
            "message": {
                "role": "assistant",
                "content": "你好！有什么可以帮助你的吗？"
            },
            "finish_reason": "stop"
        }
    ],
    "usage": {
        "prompt_tokens": 10,
        "completion_tokens": 20,
        "total_tokens": 30
    }
}
```

**解析路径**：`data["choices"][0]["message"]["content"]`

#### 错误响应处理

| HTTP 状态码 | 含义 | 程序行为 |
|-------------|------|----------|
| 401 | 密钥无效 | 打印提示，返回 `None` |
| 429 | 速率限制 | 打印提示，返回 `None` |
| 500+ | 服务端错误 | 打印状态码，返回 `None` |
| 其他非 200 | 未知错误 | 打印完整响应，返回 `None` |

### 6.2 内部函数接口

#### get_api_key()

```
功能：获取混元 API 密钥
输入：无
输出：str（成功）或 None（失败）
副作用：失败时向 stderr 打印帮助信息
依赖：os.environ, winreg（仅 Windows）
```

#### build_payload(messages)

```
功能：构建 API 请求体，自动携带 TOOLS 定义
输入：messages: list[dict] — 对话消息列表（可能含 tool 角色）
输出：dict — JSON 可序列化的请求体（含 tools 字段）
副作用：无
依赖：TOOLS 全局常量
```

#### _execute_one_tool_call(tool_call)  【新增】

```
功能：Function Call 派发器，执行单个工具调用
输入：tool_call: dict — API 返回的 tool_call 对象
      {
        "id": "call_xxx",
        "function": {"name": "count_pdf_on_desktop", "arguments": "{}"}
      }
输出：str — 函数执行结果字符串（始终返回 str，异常时返回错误描述）
副作用：打印 [工具调用] 状态日志
依赖：FUNCTION_MAP 全局映射表
```

#### call_hunyuan(messages, api_key)

```
功能：调用混元 API 发送对话请求，内部封装 FC 往返循环
输入：
  - messages: list[dict] — 对话消息列表（本函数会直接修改此列表）
  - api_key: str — API 密钥
输出：str（AI 最终回复文本）或 None（失败）
副作用：失败时打印错误信息并回滚 messages；成功时可能在 messages 中
        追加 assistant(tool_calls) 和 tool(result) 消息
依赖：requests, json, _execute_one_tool_call(), MAX_TOOL_ROUNDS
网络：发起 1~N 次 HTTPS POST 请求（N ≤ MAX_TOOL_ROUNDS）
```

#### chat_loop(api_key)

```
功能：交互式对话主循环，FC 往返对其透明
输入：api_key: str — API 密钥
输出：无（阻塞运行，直到用户退出）
副作用：读写 stdout/stdin，维护对话状态
依赖：call_hunyuan()
```

### 6.3 已注册 Function Call 工具

#### count_pdf_on_desktop

```
名称：count_pdf_on_desktop
描述：统计当前用户 Windows 桌面上的 PDF 文件数量和文件名列表。
      当用户想了解桌面有哪些 PDF 文件、需要整理桌面文档时使用。
```

**JSON Schema 定义**：

```json
{
    "type": "function",
    "function": {
        "name": "count_pdf_on_desktop",
        "description": "统计当前用户 Windows 桌面上的 PDF 文件数量和文件名列表。当用户想了解桌面有哪些 PDF 文件、需要整理桌面文档时使用。",
        "parameters": {
            "type": "object",
            "properties": {},
            "required": []
        }
    }
}
```

| 属性 | 值 | 说明 |
|------|-----|------|
| 参数数量 | 0 | 无参数，自动读取当前用户桌面 |
| 返回值 | `str` | 格式化的统计结果（路径、数量、文件列表） |
| 平台限制 | Windows | 依赖 `USERPROFILE` 环境变量 |
| 实现位置 | `count_desktop_pdf.py` | 独立模块，可单独运行 |

**FC 调用流程示意**：

```
你: 我桌面上有多少个PDF文件？

[工具调用] 执行函数: count_pdf_on_desktop()
[工具调用] 执行完成，返回 89 个字符

AI: 你的桌面上共有 3 个 PDF 文件，分别是：
    - report.pdf
    - contract.pdf
    - 笔记.PDF
```

#### 添加新工具的步骤

如需注册新的 Function Call 工具，按以下三步操作：

**步骤 1**：在 `TOOLS` 数组中追加 JSON Schema 定义

```python
# chat_cli.py → TOOLS 数组
{
    "type": "function",
    "function": {
        "name": "your_function_name",
        "description": "你的函数功能描述（模型据此判断何时调用）",
        "parameters": {
            "type": "object",
            "properties": {
                "param1": {"type": "string", "description": "参数1的描述"},
                "param2": {"type": "number", "description": "参数2的描述"}
            },
            "required": ["param1"]
        }
    }
}
```

**步骤 2**：在 `FUNCTION_MAP` 中注册映射

```python
# chat_cli.py → FUNCTION_MAP
from your_module import your_function

FUNCTION_MAP = {
    "count_pdf_on_desktop": count_pdf_on_desktop,
    "your_function_name": your_function,  # 新增
}
```

**步骤 3**：确保被调用的函数返回字符串（`str`），无副作用依赖

---

## 7. 部署配置

### 7.1 运行环境要求

| 项目 | 最低要求 |
|------|----------|
| **操作系统** | Windows 10+（部分功能依赖 winreg） |
| **Python** | 3.8+ |
| **网络** | 需访问 `api.hunyuan.cloud.tencent.com` |
| **终端** | 支持 UTF-8 编码的终端（推荐 Windows Terminal） |

### 7.2 环境变量配置

| 变量名 | 必填 | 说明 | 设置方式 |
|--------|------|------|----------|
| `hunyuan-lite-key` | 是 | 混元 Lite API 密钥 | `setx` 或系统环境变量 |

**推荐设置方式（PowerShell / CMD）**：

```powershell
# 永久设置（新终端生效，当前终端不生效）
setx hunyuan-lite-key "sk-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"
```

程序启动时会从进程环境变量和注册表中双重读取，确保新终端无需重复设置。

### 7.3 依赖安装

项目仅依赖一个第三方库：

```bash
# 使用清华源安装（优先）
pip install -i https://pypi.tuna.tsinghua.edu.cn/simple requests

# 或使用默认源
pip install requests
```

> 标准库依赖（`os`, `sys`, `io`, `json`, `glob`, `winreg`）无需额外安装。

### 7.4 启动方式

```bash
# 对话程序
python chat_cli.py

# 桌面 PDF 统计工具
python count_desktop_pdf.py
```

**对话程序交互示意**：

```
=======================================================
  混元 Lite AI 对话程序（支持 Function Call）
  模型: hunyuan-lite
  已注册函数: count_pdf_on_desktop
  输入 exit / quit / q 退出对话
=======================================================

你: 你好，请介绍一下你自己
AI: 你好！我是腾讯混元大模型...

你: 帮我看看桌面上有多少个PDF文件
[工具调用] 执行函数: count_pdf_on_desktop()
[工具调用] 执行完成，返回 89 个字符
AI: 你的桌面上共有 3 个 PDF 文件，分别是 report.pdf...

你: exit
再见！
```

---

## 8. 附录

### 8.1 常见问题排查

| 问题 | 可能原因 | 解决方案 |
|------|----------|----------|
| `[错误] 未找到 API 密钥！` | 未设置环境变量 | 执行 `setx hunyuan-lite-key "sk-xxx"` |
| `[错误] API 密钥无效或已过期` | 密钥错误或已失效 | 检查密钥是否正确，是否需要续期 |
| `[错误] 连接超时` | 网络不通 | 检查是否能访问 `api.hunyuan.cloud.tencent.com` |
| 中文输出乱码 | 终端编码问题 | 使用 Windows Terminal 或支持 UTF-8 的终端 |
| 对话上下文丢失 | 超过 20 轮自动裁剪 | 开启新会话或调整 `MAX_ROUNDS` 值 |

### 8.2 变更记录

| 日期 | 版本 | 变更内容 |
|------|------|----------|
| 2026-06-16 | v1.0 | 初始版本，创建框架文档 |
| 2026-06-16 | v1.1 | **集成 Function Call**：注册 `count_pdf_on_desktop` 工具。新增 `TOOLS`/`FUNCTION_MAP` 常量、`_execute_one_tool_call` 派发器。`call_hunyuan` 内部封装 FC 往返循环与回滚机制。`count_desktop_pdf.py` 重构为返回字符串。文档全面同步更新。 |

---

> **文档维护者**：开发团队  
> **协议**：本文档随代码一起版本管理，任何 PR 包含代码改动时必须同步更新相关章节。
