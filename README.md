# 旅游安排Agent

用 AI Agent 做旅游行程安排的学习项目（AI Learning Workbench 第二个项目）。

## 技术栈

Python 3.12 + FastAPI + OpenAI 兼容 SDK + Pydantic

## 安装

```bash
python -m pip install -r requirements.txt
```

## 配置

复制 `.env.example` 为 `.env`，填入真实值：

- `OPENAI_API_KEY`：API 密钥
- `OPENAI_BASE_URL`：服务地址（DashScope/DeepSeek 等 OpenAI 兼容服务）
- `LLM_MODEL`：模型名

`.env` 不提交，`.env.example` 只作模板。

## 启动

```bash
python -m uvicorn app.main:app --reload
```

- 接口文档：http://127.0.0.1:8000/docs
- 健康检查：http://127.0.0.1:8000/health

## 验证 LLM 连通性

```bash
python hello_llm.py
```

成功会打印一句模型回复和 token 用量。

## 测试

```bash
python -m pytest
```
