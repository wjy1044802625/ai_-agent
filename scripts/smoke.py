"""Live 冒烟(手动运行, 不进日常回归): 真实 key 调一次流式接口。

用法: 在项目根目录执行 py -3.12 scripts/smoke.py
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

from app.main import app


def main():
    with TestClient(app) as client:
        start = time.perf_counter()
        ttft = None
        chunks = 0
        with client.stream("POST", "/chat/stream", json={"message": "用一句话介绍你自己"}) as resp:
            print("status:", resp.status_code, "| content-type:", resp.headers.get("content-type"))
            for line in resp.iter_lines():
                if not line.startswith("data: "):
                    continue
                if line == "data: [DONE]":
                    break
                chunks += 1
                if ttft is None:
                    ttft = time.perf_counter() - start
        total = time.perf_counter() - start
        print(f"[TTFT={ttft * 1000:.0f}ms] [chunks={chunks}] [总耗时={total:.2f}s]")


if __name__ == "__main__":
    main()
