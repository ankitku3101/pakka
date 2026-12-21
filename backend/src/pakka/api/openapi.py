"""Write the API's OpenAPI schema to a file. Used by `make gen-types`."""

import json
import sys
from pathlib import Path

from pakka.api.app import app


def write_openapi(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # LF always, so the committed file is byte-stable across OSes
    path.write_text(json.dumps(app.openapi(), indent=2) + "\n", newline="\n")


if __name__ == "__main__":
    write_openapi(Path(sys.argv[1]))
