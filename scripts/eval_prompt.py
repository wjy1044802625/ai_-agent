"""Prompt 评测脚本：跑 data/eval_logs.jsonl，报 JSON 合法率与字段准确率。

用法（项目根目录）：py -3.12 scripts/eval_prompt.py [结果输出文件]
"""
import json
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import Settings
from app.llm import build_client
from app.prompts import EXTRACT_PROMPT_V0

FIELDS = ("timestamp", "level", "service", "message", "error_type", "user_id")


def normalize(value):
    return None if value in (None, "null") else value


def field_match(actual, expected):
    for key in set(actual) | set(expected):
        if normalize(actual.get(key)) != normalize(expected.get(key)):
            return False
    return True


def main():
    out_path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("docs/prompt_v0_results.txt")
    samples = [
        json.loads(line)
        for line in Path("data/eval_logs.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    settings = Settings()
    client = build_client(settings)

    json_ok, field_ok = 0, 0
    lines = [
        f"# prompt v0 评测  {time.strftime('%Y-%m-%d %H:%M:%S')}  模型: {settings.llm_model}"
    ]
    for sample in samples:
        resp = client.chat.completions.create(
            model=settings.llm_model,
            temperature=0,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": EXTRACT_PROMPT_V0},
                {"role": "user", "content": sample["input_log"]},
            ],
        )
        raw = resp.choices[0].message.content or ""
        try:
            actual = json.loads(raw)
            json_valid = True
        except json.JSONDecodeError as err:
            actual, json_valid = None, False
        matched = json_valid and field_match(actual, sample["expected"])
        json_ok += json_valid
        field_ok += matched
        lines.append(
            f"\n== 样本 {sample['id']} ==\n"
            f"--- 输入 ---\n{sample['input_log']}\n"
            f"--- 期望 ---\n{json.dumps(sample['expected'], ensure_ascii=False)}\n"
            f"--- 模型原始返回 ---\n{raw}\n"
            f"--- 结果: JSON合法={json_valid}, 字段全对={matched} "
            f"(tokens: prompt={resp.usage.prompt_tokens}, completion={resp.usage.completion_tokens})"
        )
        if not matched and json_valid:
            for key in FIELDS:
                if normalize(actual.get(key)) != normalize(sample["expected"].get(key)):
                    lines.append(f"    字段不符 [{key}]: 期望={sample['expected'].get(key)!r} 实际={actual.get(key)!r}")

    lines.append(f"\n== 汇总 ==\nJSON 合法: {json_ok}/{len(samples)}  字段全对: {field_ok}/{len(samples)}")
    out_path.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines[-1:]))
    print(f"详细结果已写入 {out_path}")


if __name__ == "__main__":
    main()
