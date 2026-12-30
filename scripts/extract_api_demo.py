"""真实调用验证：一条真实日志走 /extract 接口 + 5 条样本走 extract_log 服务层。

用法（项目根目录）：py -3.12 scripts/extract_api_demo.py
结果写入 docs/extract_api_demo.txt（真实调用约 6 次，少量 token 消耗）。
"""
import json
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

from app.config import Settings
from app.extract import ExtractionError, extract_log
from app.llm import build_client
from app.main import app

DEMO_LOG = (
    "2026-12-30 09:41:22 ERROR [travel-api] Failed to load itinerary for user u_30217: "
    "DatabaseError\nTraceback (most recent call last):\n"
    '  File "repo/itinerary.py", line 88, in load\n'
    "    row = self._db.query_one(sql, user_id)\n"
    "TimeoutError: db query timeout after 30s"
)

FIELDS = ("timestamp", "level", "service", "message", "error_type", "user_id")


def normalize(value):
    return None if value in (None, "null") else value


def field_match(actual: dict, expected: dict) -> bool:
    return all(normalize(actual.get(k)) == normalize(expected.get(k)) for k in FIELDS)


def main():
    lines = [f"# /extract 真实调用验证  {time.strftime('%Y-%m-%d %H:%M:%S')}"]

    with TestClient(app) as client:
        resp = client.post("/extract", json={"log": DEMO_LOG})
        lines.append(
            "\n== 接口真实调用 ==\n"
            f"状态码: {resp.status_code}  X-Request-ID: {resp.headers.get('x-request-id')}\n"
            f"响应: {json.dumps(resp.json(), ensure_ascii=False)}"
        )

    settings = Settings()
    llm = build_client(settings)
    samples = [
        json.loads(line)
        for line in Path("data/eval_logs.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    valid = matched = 0
    lines.append("\n== 5 条样本走 service 层 extract_log ==")
    for sample in samples:
        try:
            entry = extract_log(
                sample["input_log"], client=llm, model=settings.llm_model, max_attempts=settings.max_retries,
            )
            actual = entry.model_dump()
            ok = field_match(actual, sample["expected"])
            lines.append(
                f"样本 {sample['id']}: 合法=True 字段全对={ok}\n"
                f"  输出: {json.dumps(actual, ensure_ascii=False)}"
            )
            valid += 1
            matched += ok
        except ExtractionError as err:
            lines.append(f"样本 {sample['id']}: 合法=False (schema 校验失败: {[e['type'] for e in err.errors]})")

    lines.append(f"\n== 汇总 ==\n合法 {valid}/{len(samples)}  字段全对 {matched}/{len(samples)}")
    Path("docs/extract_api_demo.txt").write_text("\n".join(lines), encoding="utf-8")
    print(lines[-1])
    print("详细结果已写入 docs/extract_api_demo.txt")


if __name__ == "__main__":
    main()
