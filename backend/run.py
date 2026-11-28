"""Arranca la API. En Windows, psycopg async necesita el bucle "Selector" (no el "Proactor").

    python run.py
"""
import asyncio
import sys

import uvicorn

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

if __name__ == "__main__":
    # loop="none": uvicorn no impone su propio bucle y respeta la política de arriba.
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, loop="none")
