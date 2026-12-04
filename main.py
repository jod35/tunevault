from fastapi import FastAPI

app = FastAPI()


@app.get('/')
async def ping() -> dict:
    return {"message": "pong"}