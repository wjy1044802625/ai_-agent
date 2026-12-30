"""Prompt 评测脚本：三层统计（语法 / schema / 语义）+ 结果落盘。

用法（项目根目录）：
  py -3.12 scripts/eval_prompt.py --prompt v0
  py -3.12 scripts/eval_prompt.py --prompt v1 --out docs/prompt_v1_results.txt
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pydantic import ValidationError

from app.config import Settings
from app.llm import build_client
from app.prompts import EXTRACT_PROMPTS
from app.schemas import LogEntry

FIELDS = ("timestamp", "level", "service", "message", "error_type", "user_id")


def normalize(value):
    return None if value in (None, "null") else value


def field_match(actual: dict, expected: dict) -> bool:
    for key in set(actual) | set(expected):
        if normalize(actual.get(key)) != normalize(expected.get(key)):
            return False
    return True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--prompt", default="v1", choices=sorted(EXTRACT_PROMPTS))
    parser.add_argument("--out", default=None, help="结果输出文件，默认 docs/prompt_<版本>_results.txt")
    args = parser.parse_args()
    out_path = Path(args.out or f"docs/prompt_{args.prompt}_results.txt")

    samples = [
        json.loads(line)
        for line in Path("data/eval_logs.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    settings = Settings()
    client = build_client(settings)

    layer1 = layer2 = layer3 = 0
    lines = [f"# prompt {args.prompt} 评测  {time.strftime('%Y-%m-%d %H:%M:%S')}  模型: {settings.llm_model}"]
    for sample in samples:
        resp = client.chat.completions.create(
            model=settings.llm_model,
            temperature=0,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": EXTRACT_PROMPTS[args.prompt]},
                {"role": "user", "content": sample["input_log"]},
            ],
        )
        raw = resp.choices[0].message.content or ""
        ok1 = parsed = None
        try:
            parsed = json.loads(raw)
            ok1 = True
        except json.JSONDecodeError:
            pass
        ok2 = entry = None
        if ok1:
            try:
                entry = LogEntry.model_validate(parsed)
                ok2 = True
            except ValidationError:
                pass
        ok3 = bool(ok2 and field_match(entry.model_dump(), sample["expected"]))
        layer1 += bool(ok1)
        layer2 += bool(ok2)
        layer3 += ok3

        lines.append(
            f"\n== 样本 {sample['id']} ==\n"
            f"--- 输入 ---\n{sample['input_log']}\n"
            f"--- 期望 ---\n{json.dumps(sample['expected'], ensure_ascii=False)}\n"
            f"--- 模型原始返回 ---\n{raw}\n"
            f"--- 结果: ①JSON语法={ok1} ②Schema校验={ok2} ③字段全对={ok3} "
            f"(tokens: prompt={resp.usage.prompt_tokens}, completion={resp.usage.completion_tokens})"
        )
        if ok2 and not ok3:
            actual = entry.model_dump()
            for key in FIELDS:
                if normalize(actual.get(key)) != normalize(sample["expected"].get(key)):
                    lines.append(f"    字段不符 [{key}]: 期望={sample['expected'].get(key)!r} 实际={actual.get(key)!r}")

    lines.append(
        f"\n== 汇总 ==\n三层统计: ①JSON语法 {layer1}/{len(samples)}  "
        f"②Schema校验 {layer2}/{len(samples)}  ③字段全对 {layer3}/{len(samples)}"
    )
    out_path.write_text("\n".join(lines), encoding="utf-8")
    print(lines[-1])
    print(f"详细结果已写入 {out_path}")


if __name__ == "__main__":
    main()
