import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ong import create_app  # noqa: E402
from ong.db import conectar  # noqa: E402
from ong.services import usuarios as svc_u  # noqa: E402


@pytest.fixture(autouse=True)
def _limpar_throttle():
    from ong import security
    security._falhas.clear()


@pytest.fixture()
def app(tmp_path):
    a = create_app({"TESTING": True, "DATABASE": str(tmp_path / "t.db"), "UPLOAD_DIR": tmp_path / "up", "UPLOAD_USUARIOS_DIR": tmp_path / "upu",
                    "LOGIN_MAX_TENTATIVAS": 3})
    conn = conectar(a.config["DATABASE"])
    for nome, email, tipo in (("Ana Admin", "admin@x.com", "admin"), ("Vera Vet", "vet@x.com", "veterinario"),
                              ("Vini Voluntario", "vol@x.com", "voluntario"), ("Caio Comum", "comum@x.com", "comum")):
        svc_u.criar(conn, nome, email, "Senha-forte1", tipo)
    conn.commit()
    conn.close()
    return a


class Cliente:
    def __init__(self, app):
        self.app, self.c = app, app.test_client()

    def token(self, url="/login"):
        html = self.c.get(url).get_data(as_text=True)
        m = re.search(r'name="csrf_token" value="([^"]+)"', html)
        return m.group(1) if m else ""

    def entrar(self, email, senha="Senha-forte1"):
        return self.c.post("/login", data={"email": email, "senha": senha, "csrf_token": self.token()})

    def post(self, url, data=None, pagina=None, **kw):
        d = dict(data or {})
        d["csrf_token"] = self.token(pagina or url.rsplit("/", 1)[0] or "/")
        return self.c.post(url, data=d, **kw)

    def get(self, url, **kw):
        return self.c.get(url, **kw)

    def db(self):
        return conectar(self.app.config["DATABASE"])


@pytest.fixture()
def novo_cliente(app):
    return lambda email=None: (lambda c: (c.entrar(email) if email else None, c)[1])(Cliente(app))


ANIMAL = {"nome": "Thor", "especie": "Cachorro", "raca": "Labrador", "sexo": "Macho", "porte": "Grande",
          "data_cadastro": "2026-01-10", "observacoes": "Dócil"}
SOLIC = {"nome_adotante": "Carla Mendes", "cpf": "529.982.247-25", "telefone": "(11) 98765-4321",
         "email": "carla@example.com", "endereco": "Rua das Flores, 120, Cajamar"}
