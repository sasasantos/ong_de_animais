"""Autenticação. O acesso é só por login: contas são criadas por administradores (Usuários) ou pela CLI."""
from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for

from ..db import get_db, transacao
from ..security import (iniciar_sessao, limpar_falhas_login, login_bloqueado,
                        registrar_falha_login, url_segura)
from ..services import usuarios as svc

bp = Blueprint("auth", __name__)


@bp.route("/login", methods=["GET", "POST"])
def login():
    if g.usuario:
        return redirect(url_for("painel.dashboard"))
    proximo = request.values.get("next", "")
    email = ""
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        senha = request.form.get("senha", "")
        if login_bloqueado(email):
            flash("Muitas tentativas. Aguarde alguns minutos antes de tentar novamente.", "error")
        else:
            with transacao() as db:
                usuario, motivo = svc.autenticar(db, email, senha)
            if motivo == "ok":
                limpar_falhas_login(email)
                iniciar_sessao(usuario)
                return redirect(url_segura(proximo, url_for("painel.dashboard")))
            if motivo == "inativo":
                flash("Sua conta está inativa. Fale com um administrador.", "error")
            else:
                registrar_falha_login(email)
                flash("E-mail ou senha incorretos.", "error")
    return render_template("login.html", email=email, proximo=proximo, sem_usuarios=svc.total(get_db()) == 0)


@bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("Você saiu da sua conta.", "info")
    return redirect(url_for("auth.login"))
