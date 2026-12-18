"""Запуск сервера"""

import logging
import webbrowser
from threading import Timer
from werkzeug.serving import make_server
from market import create_app


def main():
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    app = create_app()
    try:
        server = make_server("127.0.0.1", 5050, app, threaded=True)
    except (OSError, SystemExit):
        server = make_server("127.0.0.1", 0, app, threaded=True)

    address = f"http://127.0.0.1:{server.server_port}/"
    print(f"Вектор   {address}", flush=True)
    print("Чтобы завершить работу, закройте это окно.")
    Timer(0.5, webbrowser.open, args=(address,)).start()
    try:
        server.serve_forever()
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
