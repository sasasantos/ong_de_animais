"""Acesso ao SQLite: conexão por requisição, transações e criação do esquema."""
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from flask import current_app, g

SCHEMA_PATH = Path(__file__).with_name("schema.sql")


def conectar(caminho: str) -> sqlite3.Connection:
    conn = sqlite3.connect(caminho, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        g.db = conectar(current_app.config["DATABASE"])
    return g.db


def close_db(_exc=None):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


@contextmanager
def transacao():
    """Agrupa várias escritas: confirma ao final ou desfaz tudo se algo falhar."""
    conn = get_db()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def criar_esquema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    conn.commit()


COLUNAS_NOVAS = {  # colunas acrescentadas sem reconstruir as tabelas existentes
    "usuarios": [("foto", "TEXT")],
    "vacinas": [("dose", "TEXT NOT NULL DEFAULT ''"), ("lote", "TEXT NOT NULL DEFAULT ''")],
    "consultas": [("peso_kg", "REAL"), ("retorno_em", "TEXT")],
}


def atualizar_esquema(caminho: str) -> None:
    conn = conectar(caminho)
    try:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS profissionais_saude (
                id_profissional INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT NOT NULL CHECK (length(trim(nome)) >= 2),
                especialidade TEXT NOT NULL,
                tipo_registro TEXT NOT NULL DEFAULT 'CRMV',
                registro TEXT NOT NULL DEFAULT '',
                telefone TEXT NOT NULL DEFAULT '',
                disponibilidade TEXT NOT NULL DEFAULT 'Disponível'
                    CHECK (disponibilidade IN ('Disponível','Parcial','Indisponível')),
                status TEXT NOT NULL DEFAULT 'ativo' CHECK (status IN ('ativo','inativo')),
                criado_em TEXT NOT NULL DEFAULT (datetime('now','localtime'))
            );
            CREATE INDEX IF NOT EXISTS ix_profissionais_nome ON profissionais_saude (nome COLLATE NOCASE);
            CREATE UNIQUE INDEX IF NOT EXISTS ux_profissionais_registro
                ON profissionais_saude (tipo_registro, registro) WHERE registro <> '';
            CREATE TABLE IF NOT EXISTS registros_saude (
                id_registro INTEGER PRIMARY KEY AUTOINCREMENT,
                id_animal INTEGER NOT NULL REFERENCES animais (id_animal),
                id_profissional INTEGER REFERENCES profissionais_saude (id_profissional) ON DELETE SET NULL,
                tipo TEXT NOT NULL CHECK (tipo IN ('vermifugacao','exame','medicamento','observacao')),
                titulo TEXT NOT NULL,
                data_registro TEXT NOT NULL,
                detalhes TEXT NOT NULL DEFAULT '',
                produto TEXT NOT NULL DEFAULT '',
                dosagem TEXT NOT NULL DEFAULT '',
                frequencia TEXT NOT NULL DEFAULT '',
                resultado TEXT NOT NULL DEFAULT '',
                proxima_data TEXT
            );
            CREATE INDEX IF NOT EXISTS ix_registros_saude_animal ON registros_saude (id_animal, data_registro DESC);
        """)
        for tabela, colunas in COLUNAS_NOVAS.items():
            existentes = {r[1] for r in conn.execute(f"PRAGMA table_info({tabela})")}
            if not existentes:
                continue
            for nome, tipo in colunas:
                if nome not in existentes:
                    conn.execute(f"ALTER TABLE {tabela} ADD COLUMN {nome} {tipo}")
        for tabela in ("vacinas", "consultas", "tratamentos"):
            existentes = {r[1] for r in conn.execute(f"PRAGMA table_info({tabela})")}
            if existentes and "id_profissional" not in existentes:
                conn.execute(
                    f"ALTER TABLE {tabela} ADD COLUMN id_profissional INTEGER "
                    "REFERENCES profissionais_saude (id_profissional) ON DELETE SET NULL"
                )
        conn.execute("PRAGMA user_version = 4")
        conn.commit()
    finally:
        conn.close()


def garantir_banco(caminho: str) -> bool:
    """Cria o arquivo/esquema se ainda não existir. Retorna True se criou."""
    arquivo = Path(caminho)
    if arquivo.exists() and arquivo.stat().st_size > 0:
        return False
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    conn = conectar(caminho)
    try:
        criar_esquema(conn)
    finally:
        conn.close()
    return True


def escapar_like(texto: str) -> str:
    """Escapa %, _ e \\ para uso seguro em LIKE ... ESCAPE '\\'."""
    return texto.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def paginar(total: int, pagina: int, por_pagina: int) -> dict:
    paginas = max(1, -(-total // por_pagina))
    pagina = min(max(1, pagina), paginas)
    return {
        "total": total,
        "pagina": pagina,
        "paginas": paginas,
        "por_pagina": por_pagina,
        "offset": (pagina - 1) * por_pagina,
    }
