# -*- coding: utf-8 -*-
"""
混元 Lite AI 对话命令行程序（支持 Function Call）

功能：
- 调用 hunyuan-lite 模型进行多轮对话
- 从系统环境变量 hunyuan-lite-key 读取 API 密钥
- 交互式命令行界面，输入 exit/quit 退出
- 自动维护对话上下文（历史消息）
- 完善的错误处理（密钥缺失、网络异常等）
- 支持 Function Call：大模型可自动调用本地函数（如统计桌面 PDF）
"""

import os
import sys
import json
import requests

# 导入 Function Call 可用的本地函数
from count_desktop_pdf import count_pdf_on_desktop

# 强制 UTF-8 编码输出，避免 Windows 下中文乱码
if sys.platform == "win32":
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    import winreg

# ---------- 配置 ----------
API_BASE_URL = "https://api.hunyuan.cloud.tencent.com/v1/chat/completions"
MODEL_NAME = "hunyuan-lite"
EXIT_COMMANDS = {"exit", "quit", "q"}

# 请求超时时间（秒），连接超时和读取超时分别设置
CONNECT_TIMEOUT = 15
READ_TIMEOUT = 60


ENV_KEY_NAME = "hunyuan-lite-key"

# Function Call 最大往返次数，防止模型反复调用工具导致死循环
MAX_TOOL_ROUNDS = 5

# ---------- Function Call：工具定义（JSON Schema） ----------
# 每添加一个新的可调用函数，在此数组中追加一条定义即可
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "count_pdf_on_desktop",
            "description": "统计当前用户 Windows 桌面上的 PDF 文件数量和文件名列表。"
                           "当用户想了解桌面有哪些 PDF 文件、需要整理桌面文档时使用。",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": [],
            },
        },
    },
]

# 函数名 → 实际可调用对象的映射，模型返回函数名后据此派发执行
FUNCTION_MAP = {
    "count_pdf_on_desktop": count_pdf_on_desktop,
}


def get_api_key():
    """从环境变量中读取 API 密钥，优先进程环境变量，Windows 下自动回退到注册表"""
    # 优先从当前进程环境变量读取
    key = os.environ.get(ENV_KEY_NAME)
    if key:
        return key

    # Windows 下：setx 设置的用户级变量存储在注册表中，需主动读取
    if sys.platform == "win32":
        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER, "Environment"
            ) as reg_key:
                key, _ = winreg.QueryValueEx(reg_key, ENV_KEY_NAME)
                if key:
                    return key
        except FileNotFoundError:
            pass  # 注册表中也不存在，继续走提示逻辑
        except OSError:
            pass

    print("[错误] 未找到 API 密钥！")
    print(f"请设置环境变量 {ENV_KEY_NAME}，例如：")
    print(f'  setx {ENV_KEY_NAME} "sk-xxxx"                # CMD / PowerShell（永久设置）')
    print(f'  $env:{ENV_KEY_NAME} = "sk-xxxx"             # PowerShell（仅当前窗口）')
    return None


def build_payload(messages):
    """构建 API 请求体，携带 tools 定义让模型知晓可调用函数"""
    return {
        "model": MODEL_NAME,
        "messages": messages,
        "stream": False,
        "tools": TOOLS,
    }


def _execute_one_tool_call(tool_call):
    """
    执行单个工具调用，返回执行结果字符串。

    参数：
        tool_call: API 返回的 tool_call 对象，结构为
                   {"id": "call_xxx", "function": {"name": "...", "arguments": "{...}"}}

    返回：
        函数执行结果的字符串
    """
    func_name = tool_call["function"]["name"]
    func_args_str = tool_call["function"].get("arguments", "{}")

    # 解析参数 JSON
    try:
        func_args = json.loads(func_args_str)
    except json.JSONDecodeError:
        return f"[错误] 无法解析函数参数: {func_args_str}"

    # 查找并执行对应函数
    func = FUNCTION_MAP.get(func_name)
    if func is None:
        return f"[错误] 未知函数: {func_name}，可用函数: {list(FUNCTION_MAP.keys())}"

    print(f"\n[工具调用] 执行函数: {func_name}()")
    try:
        result = func(**func_args)
        print(f"[工具调用] 执行完成，返回 {len(result)} 个字符")
        return result
    except Exception as e:
        error_msg = f"函数 {func_name} 执行异常: {e}"
        print(f"[工具调用] {error_msg}")
        return f"[错误] {error_msg}"


def call_hunyuan(messages, api_key):
    """
    调用混元 Lite API 发送对话请求，内部处理 Function Call 往返循环。

    完整流程：
    ① 发送请求（携带 tools 定义）
    ② 若模型返回 tool_calls → 本地执行函数 → 将结果追加到 messages → 回到①
    ③ 若模型返回普通文本 → 返回该文本
    ④ 最多循环 MAX_TOOL_ROUNDS 次，防止死循环

    参数：
        messages: 消息列表（本函数会直接修改此列表，追加 assistant/tool 消息）
        api_key:  API 密钥

    返回：
        成功时返回助手的最终回复文本，失败时返回 None
    """
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    # 记录 messages 初始长度，用于失败时回滚中间产生的工具消息
    original_length = len(messages)

    for _ in range(MAX_TOOL_ROUNDS):
        payload = build_payload(messages)

        try:
            response = requests.post(
                API_BASE_URL,
                headers=headers,
                json=payload,
                timeout=(CONNECT_TIMEOUT, READ_TIMEOUT),
            )
        except requests.exceptions.ConnectTimeout:
            print("[错误] 连接超时，请检查网络是否正常。")
            del messages[original_length:]  # 回滚中间消息
            return None
        except requests.exceptions.ReadTimeout:
            print("[错误] 读取响应超时，AI 可能处理时间过长，请重试。")
            del messages[original_length:]
            return None
        except requests.exceptions.ConnectionError:
            print("[错误] 网络连接失败，请检查网络状态或 API 地址是否正确。")
            del messages[original_length:]
            return None
        except requests.exceptions.RequestException as e:
            print(f"[错误] 请求异常: {e}")
            del messages[original_length:]
            return None

        # 检查 HTTP 状态码
        if response.status_code == 401:
            print("[错误] API 密钥无效或已过期，请检查 hunyuan-lite-key 环境变量。")
            del messages[original_length:]
            return None
        elif response.status_code == 429:
            print("[错误] 请求过于频繁（速率限制），请稍后重试。")
            del messages[original_length:]
            return None
        elif response.status_code >= 500:
            print(f"[错误] 服务器内部错误（HTTP {response.status_code}），请稍后重试。")
            del messages[original_length:]
            return None
        elif response.status_code != 200:
            print(f"[错误] API 返回异常状态码: {response.status_code}")
            try:
                error_detail = response.json()
                print(f"  详情: {json.dumps(error_detail, ensure_ascii=False)}")
            except (json.JSONDecodeError, ValueError):
                print(f"  响应内容: {response.text[:200]}")
            del messages[original_length:]
            return None

        # 解析响应 JSON
        try:
            data = response.json()
        except (json.JSONDecodeError, ValueError) as e:
            print(f"[错误] 解析 API 响应失败: {e}")
            del messages[original_length:]
            return None

        choices = data.get("choices", [])
        if not choices:
            print("[错误] API 响应中没有有效回复。")
            del messages[original_length:]
            return None

        choice = choices[0]
        message = choice.get("message", {})
        finish_reason = choice.get("finish_reason", "")

        # ----- 分支①：模型决定调用工具 -----
        if finish_reason == "tool_calls":
            tool_calls = message.get("tool_calls", [])
            if not tool_calls:
                print("[错误] finish_reason 为 tool_calls 但无 tool_calls 数据。")
                del messages[original_length:]
                return None

            # 将 assistant 的 tool_calls 消息追加到上下文
            messages.append(message)

            # 逐个执行工具调用，将结果作为 tool 消息追加
            for tc in tool_calls:
                result_text = _execute_one_tool_call(tc)
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "content": result_text,
                })

            # 继续循环，将工具结果发回模型获取最终回复
            continue

        # ----- 分支②：模型直接返回文本回复 -----
        content = message.get("content", "")
        if not content:
            print("[错误] AI 返回了空内容。")
            del messages[original_length:]
            return None

        return content

    # 超出最大工具调用轮次
    print(f"[错误] 工具调用达到上限（{MAX_TOOL_ROUNDS} 次），终止本轮对话。")
    del messages[original_length:]
    return None


def print_banner():
    """打印欢迎横幅"""
    func_names = ", ".join(FUNCTION_MAP.keys())
    print("=" * 55)
    print("  混元 Lite AI 对话程序（支持 Function Call）")
    print(f"  模型: {MODEL_NAME}")
    print(f"  已注册函数: {func_names}")
    print("  输入 exit / quit / q 退出对话")
    print("=" * 55)
    print()


def chat_loop(api_key):
    """
    交互式对话主循环。

    维护 messages 列表作为对话上下文，每轮都将用户输入追加为 user 消息，
    AI 回复追加为 assistant 消息，确保模型能基于历史进行连贯对话。

    call_hunyuan() 内部自动处理 Function Call 往返（工具调用在执行后
    会自动以 tool 角色消息的形式写入 messages，对 chat_loop 透明）。
    """
    messages = []  # 对话历史，可能包含 user/assistant/tool 三种角色

    while True:
        try:
            user_input = input("你: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n再见！")
            break

        if not user_input:
            continue

        # 检查是否为退出指令
        if user_input.lower() in EXIT_COMMANDS:
            print("再见！")
            break

        # 将用户消息追加到对话历史
        messages.append({"role": "user", "content": user_input})

        # 调用 API 获取回复
        print("AI: ", end="", flush=True)
        reply = call_hunyuan(messages, api_key)

        if reply is None:
            # API 调用失败，移除刚追加的用户消息避免污染上下文
            messages.pop()
            continue

        # 输出回复并追加到对话历史
        print(reply)
        messages.append({"role": "assistant", "content": reply})

        # 控制上下文长度，避免超过模型最大 token 限制
        # 简单策略：超过 20 轮对话时保留最近 20 轮（40 条消息）
        MAX_ROUNDS = 20
        if len(messages) > MAX_ROUNDS * 2:
            messages = messages[-(MAX_ROUNDS * 2):]
            print("[提示] 对话历史已自动裁剪，保留最近对话。\n")


def main():
    """程序入口"""
    print_banner()

    # 读取 API 密钥
    api_key = get_api_key()
    if api_key is None:
        sys.exit(1)

    # 进入对话循环
    chat_loop(api_key)


if __name__ == "__main__":
    main()
