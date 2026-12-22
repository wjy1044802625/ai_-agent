import sys
import time

from app.config import Settings
from app.llm import build_client, stream_chat


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    prompt = sys.argv[1] if len(sys.argv) > 1 else "介绍一下流式输出"
    settings = Settings()
    client = build_client(settings)
    messages = [
        {"role": "system", "content": "你是一个简洁的助手。"},
        {"role": "user", "content": prompt},
    ]

    start = time.perf_counter()
    ttft = None
    chars = 0
    finish_reason = None
    for event, payload in stream_chat(messages, client=client, model=settings.llm_model):
        if event == "delta":
            if ttft is None:
                ttft = time.perf_counter() - start
            print(payload, end="", flush=True)
            chars += len(payload)
        elif event == "finish":
            finish_reason = payload
    total = time.perf_counter() - start

    print()
    ttft_str = f"{ttft * 1000:.0f}ms" if ttft is not None else "无有效输出"
    line = f"[TTFT={ttft_str}] [总耗时={total:.2f}s]"
    if chars and total:
        line += f" [吞吐={chars / total:.1f}字/秒]"
    if finish_reason:
        line += f" [finish_reason={finish_reason}]"
    print(line)


if __name__ == "__main__":
    main()
