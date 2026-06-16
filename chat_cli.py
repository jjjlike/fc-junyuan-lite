# -*- coding: utf-8 -*-
"""
混元 Lite AI 对话命令行程序

功能：
- 调用 hunyuan-lite 模型进行多轮对话
- 从系统环境变量 hunyuan-lite-key 读取 API 密钥
- 交互式命令行界面，输入 exit/quit 退出
- 自动维护对话上下文（历史消息）
- 完善的错误处理（密钥缺失、网络异常等）
"""

import os
import sys
import json
import requests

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
    """构建 API 请求体"""
    return {
        "model": MODEL_NAME,
        "messages": messages,
        "stream": False,
    }


def call_hunyuan(messages, api_key):
    """
    调用混元 Lite API 发送对话请求。

    参数：
        messages: 消息列表，格式为 [{"role": "user/assistant", "content": "..."}]
        api_key:  API 密钥

    返回：
        成功时返回助手的回复文本，失败时返回 None
    """
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = build_payload(messages)

    try:
        response = requests.post(
            API_BASE_URL,
            headers=headers,
            json=payload,
            timeout=(CONNECT_TIMEOUT, READ_TIMEOUT),
        )

        # 检查 HTTP 状态码
        if response.status_code == 401:
            print("[错误] API 密钥无效或已过期，请检查 hunyuan-lite-key 环境变量。")
            return None
        elif response.status_code == 429:
            print("[错误] 请求过于频繁（速率限制），请稍后重试。")
            return None
        elif response.status_code >= 500:
            print(f"[错误] 服务器内部错误（HTTP {response.status_code}），请稍后重试。")
            return None
        elif response.status_code != 200:
            print(f"[错误] API 返回异常状态码: {response.status_code}")
            try:
                error_detail = response.json()
                print(f"  详情: {json.dumps(error_detail, ensure_ascii=False)}")
            except (json.JSONDecodeError, ValueError):
                print(f"  响应内容: {response.text[:200]}")
            return None

        # 解析响应
        data = response.json()
        choices = data.get("choices", [])
        if not choices:
            print("[错误] API 响应中没有有效回复。")
            return None

        content = choices[0].get("message", {}).get("content", "")
        if not content:
            print("[错误] AI 返回了空内容。")
            return None

        return content

    except requests.exceptions.ConnectTimeout:
        print("[错误] 连接超时，请检查网络是否正常。")
        return None
    except requests.exceptions.ReadTimeout:
        print("[错误] 读取响应超时，AI 可能处理时间过长，请重试。")
        return None
    except requests.exceptions.ConnectionError:
        print("[错误] 网络连接失败，请检查网络状态或 API 地址是否正确。")
        return None
    except requests.exceptions.RequestException as e:
        print(f"[错误] 请求异常: {e}")
        return None
    except (json.JSONDecodeError, ValueError) as e:
        print(f"[错误] 解析 API 响应失败: {e}")
        return None


def print_banner():
    """打印欢迎横幅"""
    print("=" * 50)
    print("  混元 Lite AI 对话程序")
    print(f"  模型: {MODEL_NAME}")
    print("  输入 exit / quit / q 退出对话")
    print("=" * 50)
    print()


def chat_loop(api_key):
    """
    交互式对话主循环。

    维护 messages 列表作为对话上下文，每轮都将用户输入追加为 user 消息，
    AI 回复追加为 assistant 消息，确保模型能基于历史进行连贯对话。
    """
    messages = []  # 对话历史，格式: [{"role": "...", "content": "..."}]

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
