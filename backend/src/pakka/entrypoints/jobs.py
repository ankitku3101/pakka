import threading

from pakka.settings import Settings


def main() -> None:
    Settings()
    print("jobs: ready", flush=True)
    # shortcut: idles until killed, replaced by the job queue worker in PLAN 4.1
    threading.Event().wait()


if __name__ == "__main__":
    main()
