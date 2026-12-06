"""Ponto de entrada: `python app.py` (dev) ou `flask --app app run`."""
import os

from ong import create_app

app = create_app()

if __name__ == "__main__":
    # debug só quando pedido explicitamente: FLASK_DEBUG=1 python app.py
    app.run(host="127.0.0.1", port=5000, debug=os.environ.get("FLASK_DEBUG") == "1")
