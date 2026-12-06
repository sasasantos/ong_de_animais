import sqlite3

from werkzeug.security import check_password_hash, generate_password_hash

from ..db import escapar_like
from ..errors import RegraNegocio
from . import atividades

# Hash fictício para igualar o tempo de resposta quando o e-mail não existe.
_HASH_FALSO = generate_password_hash("senha-inexistente-para-equalizar-tempo")


def hash_senha(senha: str) -> str:
    return generate_password_hash(senha)


def autenticar(db, email: str, senha: str):
    """Devolve (usuario|None, motivo). motivo: 'ok' | 'invalida' | 'inativo'."""
    u = db.execute("SELECT * FROM usuarios WHERE email = ?", (email,)).fetchone()
    ok = check_password_hash(u["senha_hash"] if u else _HASH_FALSO, senha)
    if not u or not ok:
        return None, "invalida"
    if u["status"] != "ativo":
        return None, "inativo"
    db.execute("UPDATE usuarios SET ultimo_login = datetime('now','localtime') WHERE id_usuario = ?", (u["id_usuario"],))
    return u, "ok"


def obter(db, id_usuario: int):
    return db.execute("SELECT * FROM usuarios WHERE id_usuario = ?", (id_usuario,)).fetchone()


def total(db) -> int:
    return db.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0]


def criar(db, nome, email, senha, tipo="comum", cargo="", status="ativo", exigir_troca=False) -> int:
    try:
        cur = db.execute(
            "INSERT INTO usuarios (nome, email, senha_hash, tipo, cargo, status, exigir_troca_senha) VALUES (?,?,?,?,?,?,?)",
            (nome, email, hash_senha(senha), tipo, cargo, status, 1 if exigir_troca else 0),
        )
    except sqlite3.IntegrityError:
        raise RegraNegocio("Este e-mail já está cadastrado.")
    return cur.lastrowid


def listar(db, q="", tipo="", status=""):
    where, params = [], []
    if q:
        like = f"%{escapar_like(q)}%"
        where.append("(nome LIKE ? ESCAPE '\\' OR email LIKE ? ESCAPE '\\' OR cargo LIKE ? ESCAPE '\\')")
        params += [like, like, like]
    if tipo:
        where.append("tipo = ?")
        params.append(tipo)
    if status:
        where.append("status = ?")
        params.append(status)
    w = (" WHERE " + " AND ".join(where)) if where else ""
    return db.execute(f"SELECT * FROM usuarios{w} ORDER BY status, nome COLLATE NOCASE", params).fetchall()


def _admins_ativos_restantes(db, excluindo: int) -> int:
    return db.execute(
        "SELECT COUNT(*) FROM usuarios WHERE tipo='admin' AND status='ativo' AND id_usuario != ?", (excluindo,)
    ).fetchone()[0]


def atualizar_admin(db, id_usuario: int, d: dict, ator: int) -> None:
    atual = obter(db, id_usuario)
    if not atual:
        raise RegraNegocio("Usuário não encontrado.")
    perde_admin = atual["tipo"] == "admin" and atual["status"] == "ativo" and (d["tipo"] != "admin" or d["status"] != "ativo")
    if perde_admin and _admins_ativos_restantes(db, id_usuario) == 0:
        raise RegraNegocio("O sistema precisa ter ao menos um administrador ativo.")
    if id_usuario == ator and (d["tipo"] != atual["tipo"] or d["status"] != "ativo"):
        raise RegraNegocio("Você não pode alterar seu próprio perfil de acesso ou desativar a própria conta.")
    campos = {"nome": d["nome"], "email": d["email"], "tipo": d["tipo"], "cargo": d["cargo"], "status": d["status"], "id": id_usuario}
    invalida = d["tipo"] != atual["tipo"] or d["status"] != atual["status"] or bool(d["senha"])
    sql = "UPDATE usuarios SET nome=:nome, email=:email, tipo=:tipo, cargo=:cargo, status=:status"
    if d["senha"]:
        sql += ", senha_hash=:senha_hash, exigir_troca_senha=1"  # senha definida pelo admin é temporária
        campos["senha_hash"] = hash_senha(d["senha"])
    if invalida:
        sql += ", sessao_versao = sessao_versao + 1"
    try:
        db.execute(sql + " WHERE id_usuario=:id", campos)
    except sqlite3.IntegrityError:
        raise RegraNegocio("Este e-mail já está em uso por outro usuário.")
    atividades.registrar(db, ator, "usuario", "usuario", id_usuario, f"Atualizou o usuário {d['nome']}")


def atualizar_perfil(db, id_usuario: int, d: dict) -> None:
    try:
        db.execute("UPDATE usuarios SET nome=?, email=?, cargo=? WHERE id_usuario=?",
                   (d["nome"], d["email"], d["cargo"], id_usuario))
    except sqlite3.IntegrityError:
        raise RegraNegocio("Este e-mail já está em uso por outro usuário.")


def alterar_senha(db, id_usuario: int, atual: str, nova: str) -> int:
    u = obter(db, id_usuario)
    if not u or not check_password_hash(u["senha_hash"], atual):
        raise RegraNegocio("A senha atual está incorreta.")
    db.execute("UPDATE usuarios SET senha_hash=?, exigir_troca_senha=0, sessao_versao=sessao_versao+1 WHERE id_usuario=?",
               (hash_senha(nova), id_usuario))
    return obter(db, id_usuario)["sessao_versao"]


def encerrar_sessoes(db, id_usuario: int) -> int:
    db.execute("UPDATE usuarios SET sessao_versao = sessao_versao + 1 WHERE id_usuario = ?", (id_usuario,))
    return obter(db, id_usuario)["sessao_versao"]


def definir_foto(db, id_usuario: int, arquivo: str | None) -> str | None:
    """Troca a foto de perfil e devolve o nome da foto anterior (para o chamador apagar do disco)."""
    antiga = obter(db, id_usuario)["foto"]
    db.execute("UPDATE usuarios SET foto = ? WHERE id_usuario = ?", (arquivo, id_usuario))
    return antiga
