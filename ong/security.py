"""Autenticação, sessão, CSRF, permissões e proteção contra força bruta."""
import hmac
import secrets
import threading
import time
from functools import wraps
from urllib.parse import urlparse

from flask import abort, current_app, flash, g, redirect, request, session, url_for

from .constants import tem_permissao
from .db import get_db

METODOS_SEGUROS = {"GET", "HEAD", "OPTIONS"}


# ---------- CSRF ----------
def csrf_token() -> str:
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_urlsafe(32)
    return session["_csrf"]


def validar_csrf() -> None:
    if request.method in METODOS_SEGUROS:
        return
    enviado = request.form.get("csrf_token") or request.headers.get("X-CSRFToken") or ""
    esperado = session.get("_csrf", "")
    if not esperado or not hmac.compare_digest(enviado, esperado):
        abort(400, description="Sua sessão expirou ou o formulário é inválido. Recarregue a página e tente de novo.")


# ---------- Sessão ----------
def iniciar_sessao(usuario) -> None:
    session.clear()
    session["uid"] = usuario["id_usuario"]
    session["sv"] = usuario["sessao_versao"]
    session.permanent = True
    csrf_token()


def carregar_usuario() -> None:
    g.usuario = None
    uid = session.get("uid")
    if not uid:
        return
    row = get_db().execute("SELECT * FROM usuarios WHERE id_usuario = ?", (uid,)).fetchone()
    if row and row["status"] == "ativo" and row["sessao_versao"] == session.get("sv"):
        g.usuario = row
    else:
        session.clear()


ROTAS_LIVRES_TROCA = {"usuarios.perfil", "usuarios.trocar_senha", "auth.logout", "static"}


def exigir_troca_de_senha():
    """before_request: conta com senha temporária/fraca só pode trocar a senha ou sair."""
    u = g.get("usuario")
    if u and u["exigir_troca_senha"] and request.endpoint not in ROTAS_LIVRES_TROCA:
        flash("Por segurança, defina uma nova senha para continuar.", "warning")
        return redirect(url_for("usuarios.perfil") + "#senha")


def url_segura(destino: str | None, padrao: str) -> str:
    """Evita open redirect: só aceita caminhos internos."""
    if not destino:
        return padrao
    p = urlparse(destino)
    if p.scheme or p.netloc or not destino.startswith("/") or destino.startswith("//") or "\\" in destino:
        return padrao
    return destino


# ---------- Decoradores ----------
def login_required(view):
    @wraps(view)
    def envoltorio(*args, **kwargs):
        if g.get("usuario") is None:
            return redirect(url_for("auth.login", next=request.full_path.rstrip("?")))
        return view(*args, **kwargs)
    return envoltorio


def permissao_required(permissao: str):
    def decorador(view):
        @wraps(view)
        @login_required
        def envoltorio(*args, **kwargs):
            if not tem_permissao(g.usuario["tipo"], permissao):
                abort(403)
            return view(*args, **kwargs)
        return envoltorio
    return decorador


def pode(permissao: str) -> bool:
    u = g.get("usuario")
    return bool(u) and tem_permissao(u["tipo"], permissao)


# ---------- Limite de tentativas de login (em memória, por processo) ----------
_falhas: dict[str, list[float]] = {}
_lock = threading.Lock()


def _chave(email: str) -> str:
    return f"{request.remote_addr}|{email.lower()}"


def _recentes(chave: str) -> list[float]:
    janela = current_app.config["LOGIN_JANELA_SEGUNDOS"]
    agora = time.time()
    lista = [t for t in _falhas.get(chave, []) if agora - t < janela]
    _falhas[chave] = lista
    return lista


def login_bloqueado(email: str) -> bool:
    with _lock:
        return len(_recentes(_chave(email))) >= current_app.config["LOGIN_MAX_TENTATIVAS"]


def registrar_falha_login(email: str) -> None:
    with _lock:
        _recentes(_chave(email)).append(time.time())


def limpar_falhas_login(email: str) -> None:
    with _lock:
        _falhas.pop(_chave(email), None)
