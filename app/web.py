from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import PlainTextResponse

from app.db import connect, init_schema


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Runs once at startup: make sure the tables exist
    init_schema()
    yield


app = FastAPI(lifespan=lifespan)


@app.get("/", response_class=PlainTextResponse)
def index():
    # Touch the DB so "OK" really means app + database both work
    with connect() as conn:
        conn.execute("SELECT 1")
    return "OK"
