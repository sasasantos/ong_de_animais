from flask import Blueprint, redirect, render_template, request, url_for

from ..db import get_db
from ..security import login_required
from ..services import dashboard as svc

bp = Blueprint("painel", __name__)

_SECOES_ANTIGAS = {"saude": "saude.geral", "adocoes": "adocoes.lista", "usuarios": "usuarios.lista", "perfil": "usuarios.perfil"}


@bp.route("/dashboard")
@login_required
def dashboard():
    antiga = (request.args.get("secao") or "").strip().lower()  # compatibilidade com links antigos
    if antiga in _SECOES_ANTIGAS:
        return redirect(url_for(_SECOES_ANTIGAS[antiga]))
    return render_template("dashboard.html", d=svc.montar(get_db()))
