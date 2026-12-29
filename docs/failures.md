# 踩坑记录

格式：现象 → 根因 → 修法 → 怎么验证的。面试讲失败案例就从这里攒。

## 1. Windows 控制台 GBK 编码崩掉模型输出（W1·周二）

- 现象：stream_chat.py 打印带 ✅ 的模型回复时抛 `UnicodeEncodeError: 'gbk' codec can't encode character '\u2705'`
- 根因：Windows 控制台默认 GBK 编码，编不了 emoji；模型输出不可控，什么字符都可能出现
- 修法：脚本开头 `sys.stdout.reconfigure(encoding="utf-8")`
- 验证：同一条 prompt 重跑，完整输出 + TTFT 指标正常

## 2. SDK 内置重试与自研重试叠乘（W1·周四）

- 现象：核算最坏等待时间时发现不对——理论 3 次尝试，实际可能是 9 次真实请求
- 根因：openai SDK 默认 `max_retries=2`，遇到 429/5xx 会在内部再试 2 次，外层 `with_retry` 再套 3 次，最坏 3×3=9 次 × 10s 超时
- 修法：`OpenAI(..., max_retries=0)` 关闭内置重试，重试控制权收归 `with_retry` 一处
- 验证：401 用例断言 create 恰好被调用 1 次（不重试）；超时用例断言恰好 3 次

## 3. 退避单测的边界差一（W1·周六）

- 现象：`test_with_retry_backoff_sequence` 红，断言的 sleep 序列没拿到，异常直接泄出
- 根因：假函数设计为失败 3 次，而 `max_attempts` 默认是 3——第 3 次失败就触底抛出，永远轮不到成功
- 修法：测"重试后成功"的用例显式传 `max_attempts=4`，记住铁律：**失败次数必须小于尝试次数**
- 验证：`pytest -q` 17 passed
