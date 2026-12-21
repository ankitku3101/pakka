import uvicorn

from pakka.api.app import app
from pakka.settings import Settings


def main() -> None:
    Settings()
    uvicorn.run(app, host="0.0.0.0", port=8000)


if __name__ == "__main__":
    main()
