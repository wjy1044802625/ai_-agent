# 旅游安排Agent

用 AI Agent 做旅游行程安排的学习项目。当前是 W1 成果：一个带流式输出、超时重试、JSON 日志和离线回归测试的 LLM 服务基座。

## 快速开始

需要 Python 3.12（本机用 `py -3.12` 调用）。

```bash
py -3.12 -m pip install -r requirements.txt
copy .env.example .env       # 然后填入真实值；Linux/Mac 用 cp
py -3.12 -m uvicorn app.main:app --reload
```

启动后打开 http://127.0.0.1:8000/docs 查看接口文档。

### .env 变量清单

| 变量 | 说明 | 示例 |
|---|---|---|
| OPENAI_API_KEY | API 密钥（必填） | `sk-...` |
| OPENAI_BASE_URL | OpenAI 兼容服务地址 | `https://dashscope.aliyuncs.com/compatible-mode/v1` |
| LLM_MODEL | 模型名 | `qwen-plus` |
| REQUEST_TIMEOUT | 单次请求超时（秒） | `10` |
| MAX_RETRIES | 最大尝试次数 | `3` |

`.env` 不提交（.gitignore 已挡），`.env.example` 只是模板。

## API 示例

```bash
# 普通调用
curl -X POST http://127.0.0.1:8000/chat -H "Content-Type: application/json" \
  -d '{"message": "answer in one word: 1+1=?"}'

# 流式调用（-N 关闭 curl 缓冲，否则 SSE 会攒到最后才显示）
curl -N -X POST http://127.0.0.1:8000/chat/stream -H "Content-Type: application/json" \
  -d '{"message": "hi"}'
```

普通调用响应示例：

```json
{"reply": "2", "model": "qwen-plus", "latency_ms": 1471}
```

流式响应是 SSE 帧：`data: {"text": "..."}\n\n` 逐段推送，`data: [DONE]\n\n` 结束。

## 测试与验收

```bash
py -3.12 -m pytest -q          # 离线回归：全 mock 上游，零真实调用
py -3.12 scripts/smoke.py      # live 冒烟：真实 key 调一次流式接口（手动）
py -3.12 stream_chat.py "hi"   # CLI 流式输出 + TTFT/吞吐指标
```

实测数字（qwen-plus，2026-12-29）：

- 回归：`17 passed in 0.41s`（覆盖接口正确 / 流式 / Key 与超时可控 / JSON 日志）
- live 冒烟：`TTFT=930ms`，11 个增量片段，总耗时 1.87s
- CLI 流式基线：TTFT ≈ 0.5~0.9s，吞吐 ≈ 60~80 字/秒

## 已知限制

- 无虚拟环境，依赖装在全局 Python（学习计划如此）；多项目并行时可能版本冲突
- `/chat` 是单轮对话，请求里没有 history（W2 起扩展）
- `ChatRequest.stream` 字段预留未启用（流式走独立的 `/chat/stream`）
- 429 的 `Retry-After` 头优先等待未实现（W9 补）
- Windows Git Bash 下 curl 发中文会因 GBK 编码损坏字节，测中文请用 Python 客户端或英文 payload

## 回归清单（W1）

| # | 覆盖点 | 断言要点 |
|---|---|---|
| 1 | /chat 正常 | 200 + reply/model/latency_ms + X-Request-ID 响应头 |
| 2 | 空 message | 422 |
| 3 | 缺 message | 422 + detail.loc 指向 body.message |
| 4 | 超长 message（2001 字） | 422 |
| 5 | 上游超时 | 重试 3 次后 504 + detail="upstream timeout" |
| 6 | 上游 5xx | 可重试（3 次调用），耗尽后 502 |
| 7 | 上游 401 | 不重试（仅 1 次调用），直接 502 |
| 8 | /chat/stream | text/event-stream + data: JSON 事件帧 + data: [DONE] 收尾 |
| 9 | JSON 日志 | 每行可 json.loads，带 request_id/latency_ms，假 key 不出现 |
| 10 | with_retry | 400/401/403/404/422 不重试；退避 1s→2s→4s 封顶 8s；耗尽抛原异常 |
