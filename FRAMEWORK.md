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
  - [5.5 Function Call 生命周期（预留能力）](#55-function-call-生命周期预留能力)
- [6. API 接口定义](#6-api-接口定义)
  - [6.1 混元 Lite Chat Completions API](#61-混元-lite-chat-completions-api)
  - [6.2 内部函数接口](#62-内部函数接口)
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
| **Function Call 可扩展** | 架构上已预留 FC 扩展点，可平滑集成工具调用 |

---

## 2. 系统架构设计

```
┌───────────────────────────────────────────────────────┐
│                    chat_cli.py                        │
│                                                       │
│  ┌──────────┐   ┌──────────┐   ┌──────────────────┐  │
│  │  get_api  │   │  build_  │   │  call_hunyuan()  │  │
│  │  _key()   │   │  payload │   │                  │  │
│  │           │   │  ()      │   │  HTTP POST ──────┼──┼──▶ 腾讯混元 API
│  │ 环境变量  │   │          │   │  请求/响应处理    │  │
│  │ + 注册表  │   │  构造    │   │                  │  │
│  │ 双重读取  │   │  JSON    │   │                  │  │
│  └──────────┘   └──────────┘   └──────────────────┘  │
│                                                       │
│  ┌──────────────────────────────────────────────────┐ │
│  │              chat_loop() 对话主循环               │ │
│  │  messages[] ──▶ user 输入 ──▶ API 调用 ──▶ 回显  │ │
│  │  上下文裁剪（>20轮）      异常恢复（pop回滚）      │ │
│  └──────────────────────────────────────────────────┘ │
│                                                       │
│  ┌──────────────────┐                                │
│  │  count_desktop_  │  独立工具脚本                    │
│  │  pdf.py          │  桌面 PDF 文件统计               │
│  └──────────────────┘                                │
└───────────────────────────────────────────────────────┘
```

### 架构特点

- **单进程 CLI 架构**：无服务端 / 无数据库 / 无多线程
- **请求-响应模式**：每次用户输入触发一次同步 HTTP 请求
- **状态全在内存**：`messages` 列表承载全部对话上下文，进程退出即销毁
- **外部依赖仅 `requests`**：用于 HTTP 通信

---

## 3. 目录结构说明

```
fc-junyuan-lite/                  # 项目根目录
├── FRAMEWORK.md                  # 【本文档】框架文档
├── chat_cli.py                   # 核心模块：混元 AI 对话 CLI
│   ├── get_api_key()             #    - API 密钥获取（环境变量 + 注册表）
│   ├── build_payload()           #    - 请求体构建
│   ├── call_hunyuan()            #    - API 调用与响应解析
│   ├── print_banner()            #    - 欢迎横幅
│   ├── chat_loop()               #    - 交互式对话主循环
│   └── main()                    #    - 程序入口
├── count_desktop_pdf.py          # 工具模块：Windows 桌面 PDF 文件统计
│   └── count_pdf_on_desktop()    #    - 核心逻辑
└── .codebuddy/                   # IDE 辅助目录（非项目代码）
    └── memory/                   # 工作记忆存储
```

> **说明**：本项目当前不涉及数据库，无 `migrations/`、`models/` 等目录。

---

## 4. 核心模块功能与依赖关系

### 4.1 chat_cli.py — 主对话模块

**文件路径**：`chat_cli.py`  
**代码行数**：221 行  
**职责**：混元 Lite AI 对话的命令行入口

#### 模块常量

| 常量 | 值 | 说明 |
|------|-----|------|
| `API_BASE_URL` | `https://api.hunyuan.cloud.tencent.com/v1/chat/completions` | 混元 Chat API 端点 |
| `MODEL_NAME` | `hunyuan-lite` | 模型名称 |
| `EXIT_COMMANDS` | `{"exit", "quit", "q"}` | 退出指令集合 |
| `CONNECT_TIMEOUT` | `15` 秒 | TCP 连接超时 |
| `READ_TIMEOUT` | `60` 秒 | 响应读取超时 |
| `ENV_KEY_NAME` | `hunyuan-lite-key` | 密钥环境变量名 |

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

构造符合混元 API 规范的请求体。当前仅包含 `model`、`messages`、`stream` 三个字段，已预留 `tools` 扩展位置。

```python
# 输入
messages = [{"role": "user", "content": "你好"}]

# 输出
{
    "model": "hunyuan-lite",
    "messages": [{"role": "user", "content": "你好"}],
    "stream": False
}
```

**FC 扩展点**：如需集成 Function Call，在此函数中追加 `"tools"` 字段即可。

##### call_hunyuan()

```
签名：call_hunyuan(messages: list[dict], api_key: str) -> Optional[str]
```

**核心职责**：发起 HTTP POST 请求到混元 API，处理完整响应生命周期。

**错误处理矩阵**：

| 场景 | 处理方式 | 返回值 |
|------|----------|--------|
| HTTP 401 | 提示密钥无效 | `None` |
| HTTP 429 | 提示速率限制 | `None` |
| HTTP 5xx | 提示服务端错误 | `None` |
| HTTP 其他非 200 | 打印响应详情 | `None` |
| 连接超时 | 提示检查网络 | `None` |
| 读取超时 | 提示重试 | `None` |
| 连接错误 | 提示检查网络/URL | `None` |
| JSON 解析失败 | 打印原始响应 | `None` |
| 成功 | 返回 `choices[0].message.content` | `str` |

```python
# 使用示例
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
5. 调用 `call_hunyuan()` 发送整个 `messages`
6. 成功时将 AI 回复 `append` 到 `messages`
7. 失败时 `pop()` 刚追加的用户消息（防止污染上下文）
8. 超过 20 轮时裁剪至最近 20 轮

```python
# 上下文回滚：API 失败时不保存用户输入
messages.append({"role": "user", "content": user_input})  # 先追加
reply = call_hunyuan(messages, api_key)
if reply is None:
    messages.pop()  # 失败则回滚
```

### 4.2 count_desktop_pdf.py — 桌面 PDF 统计工具

**文件路径**：`count_desktop_pdf.py`  
**代码行数**：37 行  
**职责**：统计当前用户 Windows 桌面上的 `.pdf` 文件数量并列出文件名

#### count_pdf_on_desktop()

```
签名：count_pdf_on_desktop() -> None
```

**逻辑流程**：

1. 通过 `os.environ['USERPROFILE']` 拼接桌面路径
2. 使用 `glob` 分别匹配 `*.pdf` 和 `*.PDF`（Windows 下不区分大小写，但 glob 区分）
3. `set()` 去重
4. 输出统计数量与文件列表

> **注意**：此脚本仅适用于 Windows 平台（依赖 `USERPROFILE` 环境变量）。

### 4.3 模块依赖图

```
chat_cli.py
  ├── os          (标准库：环境变量)
  ├── sys         (标准库：退出码、平台检测、stdout 编码)
  ├── io          (标准库：UTF-8 流包装)
  ├── json        (标准库：请求/响应序列化)
  ├── requests    (第三方：HTTP 客户端)
  └── winreg      (标准库：Windows 注册表读取，仅 win32)

count_desktop_pdf.py
  ├── os          (标准库：路径操作)
  └── glob        (标准库：文件模式匹配)
```

两个模块之间**无相互依赖**，均为独立可运行的脚本。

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

### 5.5 Function Call 生命周期（预留能力）

当前代码未直接集成 Function Call，但架构已预留扩展点。FC 的生命周期如下：

```
① 代码中定义 tools 数组（JSON Schema 描述函数签名）
        ↓
② 在 build_payload() 中将 tools 注入请求体
        ↓
③ 混元 API 在推理时判断：是否需要调用工具？
        │
   ┌────┴────┐
   │ 需要调用  │  → 返回 finish_reason="tool_calls"
   │          │    包含 function.name + arguments
   └────┬────┘
        ↓
④ 本地程序执行对应函数，获取结果
        ↓
⑤ 将结果以 role="tool" 消息回传给 API
        ↓
⑥ API 基于函数结果生成最终自然语言回复
```

**集成方案**：在 `call_hunyuan()` 中增加对 `finish_reason == "tool_calls"` 的判断分支，循环处理直到拿到 `finish_reason == "stop"`。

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
功能：构建 API 请求体
输入：messages: list[dict] — 对话消息列表
输出：dict — JSON 可序列化的请求体
副作用：无
依赖：无外部依赖
```

#### call_hunyuan(messages, api_key)

```
功能：调用混元 API 发送对话请求
输入：
  - messages: list[dict] — 对话消息列表
  - api_key: str — API 密钥
输出：str（AI 回复文本）或 None（失败）
副作用：失败时打印错误信息
依赖：requests, json
网络：发起 HTTPS POST 请求
```

#### chat_loop(api_key)

```
功能：交互式对话主循环
输入：api_key: str — API 密钥
输出：无（阻塞运行，直到用户退出）
副作用：读写 stdout/stdin，维护对话状态
依赖：call_hunyuan()
```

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
==================================================
  混元 Lite AI 对话程序
  模型: hunyuan-lite
  输入 exit / quit / q 退出对话
==================================================

你: 你好，请介绍一下你自己
AI: 你好！我是腾讯混元大模型...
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

---

> **文档维护者**：开发团队  
> **协议**：本文档随代码一起版本管理，任何 PR 包含代码改动时必须同步更新相关章节。
