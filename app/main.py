from fastapi import FastAPI

app = FastAPI(title="Travel Agent Lab")


@app.get("/health")
def health():
    return {"status": "ok"}
