from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from .. import forms
from ..constants import CALENDARIO_VACINAL, DOSES, TIPOS_REGISTRO_SAUDE, VACINAS_SUGERIDAS
from ..db import get_db, transacao
from ..errors import RegraNegocio
from ..security import login_required, permissao_required
from ..services import animais as svc_animais
from ..services import saude as svc
from ._util import arg_texto

bp = Blueprint("saude", __name__, url_prefix="/saude")


@bp.route("/")
@login_required
def geral():
    db = get_db()
    q = arg_texto("q")
    busca = svc_animais.listar(db, {"q": q}, 1, 8)[0] if q else []
    return render_template("saude.html", r=svc.resumo_geral(db), q=q, busca=busca)


def _pagina(id_animal, erros=None, dados=None, aberto=None):
    db = get_db()
    a = svc_animais.obter(db, id_animal)
    if not a:
        abort(404)
    profissionais = db.execute(
        "SELECT id_profissional, nome, especialidade, tipo_registro, registro FROM profissionais_saude "
        "WHERE status='ativo' ORDER BY nome COLLATE NOCASE"
    ).fetchall()
    return render_template("saude_animal.html", a=a, p=svc.prontuario(db, id_animal),
                           erros=erros or {}, dados=dados or {}, aberto=aberto, doses=DOSES,
                           profissionais=profissionais, tipos_registro=TIPOS_REGISTRO_SAUDE,
                           sugestoes=VACINAS_SUGERIDAS.get(a["especie"], []),
                           calendario=CALENDARIO_VACINAL.get(a["especie"], ""))


@bp.route("/<int:id_animal>")
@login_required
def animal(id_animal: int):
    return _pagina(id_animal, aberto=request.args.get("novo"))


def _registrar(tipo, validar, registrar, mensagem):
    def view(id_animal: int):
        dados, erros = validar(request.form)
        if erros:
            flash("Confira os campos destacados.", "error")
            return _pagina(id_animal, erros, request.form, tipo)
        try:
            with transacao() as db:
                registrar(db, id_animal, dados, g.usuario["id_usuario"])
            flash(mensagem, "success")
        except RegraNegocio as e:
            flash(str(e), "error")
            return _pagina(id_animal, {}, request.form, tipo)
        return redirect(url_for("saude.animal", id_animal=id_animal))
    view.__name__ = f"registrar_{tipo}"
    return view


for _tipo, _validar, _registrar_fn, _msg in (
    ("vacina", forms.vacina, svc.registrar_vacina, "Vacina registrada."),
    ("consulta", forms.consulta, svc.registrar_consulta, "Consulta registrada."),
    ("tratamento", forms.tratamento, svc.registrar_tratamento, "Tratamento registrado."),
):
    bp.add_url_rule(f"/<int:id_animal>/{_tipo}s", endpoint=f"registrar_{_tipo}",
                    view_func=permissao_required("saude:escrever")(_registrar(_tipo, _validar, _registrar_fn, _msg)),
                    methods=["POST"])


@bp.route("/<int:id_animal>/registros/<tipo>", methods=["POST"])
@permissao_required("saude:escrever")
def registrar_registro(id_animal: int, tipo: str):
    if tipo not in TIPOS_REGISTRO_SAUDE:
        abort(404)
    dados, erros = forms.registro_saude(request.form, tipo)
    if erros:
        flash("Confira os campos destacados.", "error")
        return _pagina(id_animal, erros, request.form, tipo)
    try:
        with transacao() as db:
            svc.registrar_registro(db, id_animal, dados, g.usuario["id_usuario"])
        flash(f"{TIPOS_REGISTRO_SAUDE[tipo]} registrado(a).", "success")
    except RegraNegocio as e:
        flash(str(e), "error")
        return _pagina(id_animal, {}, request.form, tipo)
    return redirect(url_for("saude.animal", id_animal=id_animal))


@bp.route("/tratamentos/<int:id_tratamento>/status", methods=["POST"])
@permissao_required("saude:escrever")
def status_tratamento(id_tratamento: int):
    novo = forms.status_tratamento(request.form.get("status"))
    try:
        if not novo:
            raise RegraNegocio("Status de tratamento inválido.")
        with transacao() as db:
            id_animal = svc.mudar_status_tratamento(db, id_tratamento, novo, g.usuario["id_usuario"])
        flash("Tratamento atualizado. O status do animal foi reavaliado automaticamente.", "success")
        return redirect(url_for("saude.animal", id_animal=id_animal))
    except RegraNegocio as e:
        flash(str(e), "error")
        return redirect(url_for("saude.geral"))


@bp.route("/<tipo>/<int:id_registro>/remover", methods=["POST"])
@permissao_required("saude:escrever")
def remover(tipo: str, id_registro: int):
    try:
        with transacao() as db:
            id_animal = svc.remover_registro(db, tipo, id_registro, g.usuario["id_usuario"])
        flash("Registro removido.", "success")
        return redirect(url_for("saude.animal", id_animal=id_animal))
    except RegraNegocio as e:
        flash(str(e), "error")
        return redirect(url_for("saude.geral"))
