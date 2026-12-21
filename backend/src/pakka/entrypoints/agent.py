import threading

from pakka.settings import Settings


def main() -> None:
    Settings()
    print("agent: ready", flush=True)
    # shortcut: idles until killed, replaced by the LiveKit worker in PLAN 3.1
    threading.Event().wait()


if __name__ == "__main__":
    main()
