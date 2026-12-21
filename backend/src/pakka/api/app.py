from fastapi import FastAPI

from pakka.contracts.health import Health

app = FastAPI(title="Pakka")


@app.get("/healthz")
def healthz() -> Health:
    return Health(status="ok")
