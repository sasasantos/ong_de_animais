"""Fábrica da aplicação Flask da ONG."""
import logging
from datetime import date, datetime

from flask import Flask, g, render_template, request, url_for

from config import BASE_DIR, Config

from . import constants as C
from . import security
from .db import atualizar_esquema, close_db, garantir_banco


def create_app(config: dict | None = None) -> Flask:
    app = Flask(
        __name__,
        template_folder=str(BASE_DIR / "templates"),
        static_folder=str(BASE_DIR / "static"),
    )
    app.config.from_object(Config)
    if config:
        app.config.update(config)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if garantir_banco(app.config["DATABASE"]):
        app.logger.info("Banco novo criado em %s — rode `flask --app app create-admin`.", app.config["DATABASE"])
    else:
        atualizar_esquema(app.config["DATABASE"])

    app.teardown_appcontext(close_db)
    app.before_request(security.carregar_usuario)
    app.before_request(security.validar_csrf)
    app.before_request(security.exigir_troca_de_senha)

    _registrar_blueprints(app)
    _registrar_template_helpers(app)
    _registrar_erros(app)
    _registrar_seguranca_http(app)

    from .cli import registrar_comandos
    registrar_comandos(app)
    return app


def _registrar_blueprints(app: Flask) -> None:
    from .routes import adocoes, animais, auth, painel, profissionais, publico, saude, usuarios
    for modulo in (publico, auth, painel, animais, saude, profissionais, adocoes, usuarios):
        app.register_blueprint(modulo.bp)


def _registrar_template_helpers(app: Flask) -> None:
    # Globais (visíveis também dentro de macros importados)
    app.jinja_env.globals.update(csrf_token=security.csrf_token, pode=security.pode)

    @app.context_processor
    def contexto():
        return {
            "usuario": g.get("usuario"),
            "csrf_token": security.csrf_token,
            "pode": security.pode,
            "ONG_NOME": app.config["ONG_NOME"],
            "ONG_SUBTITULO": app.config["ONG_SUBTITULO"],
            "STATUS_ANIMAL": C.STATUS_ANIMAL,
            "STATUS_SOLICITACAO": C.STATUS_SOLICITACAO,
            "STATUS_TRATAMENTO": C.STATUS_TRATAMENTO,
            "TIPOS_REGISTRO_SAUDE": C.TIPOS_REGISTRO_SAUDE,
            "PERFIS": C.PERFIS,
            "ESPECIES": C.ESPECIES,
            "SEXOS": C.SEXOS,
            "PORTES": C.PORTES,
            "hoje": date.today().isoformat(),
        }

    @app.template_global()
    def foto_url(animal) -> str | None:
        nome = animal["foto"] if animal and animal["foto"] else None
        return url_for("static", filename=f"uploads/animais/{nome}") if nome else None

    @app.template_global()
    def foto_usuario_url(u) -> str | None:
        nome = u["foto"] if u and "foto" in u.keys() and u["foto"] else None
        return url_for("static", filename=f"uploads/usuarios/{nome}") if nome else None

    @app.template_global()
    def url_pagina(pagina: int) -> str:
        args = {k: v for k, v in request.args.items() if k != "pagina"}
        args["pagina"] = pagina
        return url_for(request.endpoint, **{**request.view_args, **args})

    @app.template_filter("data_br")
    def data_br(valor):
        if not valor:
            return "—"
        try:
            return datetime.strptime(str(valor)[:10], "%Y-%m-%d").strftime("%d/%m/%Y")
        except ValueError:
            return str(valor)

    @app.template_filter("datahora_br")
    def datahora_br(valor):
        if not valor:
            return "—"
        try:
            return datetime.strptime(str(valor)[:16], "%Y-%m-%d %H:%M").strftime("%d/%m/%Y às %H:%M")
        except ValueError:
            return str(valor)

    @app.template_filter("idade")
    def idade(nasc):
        try:
            d = datetime.strptime(str(nasc)[:10], "%Y-%m-%d").date()
        except (ValueError, TypeError):
            return "Idade não informada"
        hoje = date.today()
        meses = (hoje.year - d.year) * 12 + hoje.month - d.month - (hoje.day < d.day)
        if meses < 1:
            return "Recém-nascido"
        if meses < 12:
            return f"{meses} {'mês' if meses == 1 else 'meses'}"
        anos, resto = divmod(meses, 12)
        txt = f"{anos} {'ano' if anos == 1 else 'anos'}"
        return txt + (f" e {resto} {'mês' if resto == 1 else 'meses'}" if resto else "")

    @app.template_filter("relativo")
    def relativo(valor):
        try:
            d = datetime.strptime(str(valor)[:10], "%Y-%m-%d").date()
        except (ValueError, TypeError):
            return ""
        n = (d - date.today()).days
        if n == 0:
            return "hoje"
        if n == 1:
            return "amanhã"
        if n == -1:
            return "ontem"
        return f"em {n} dias" if n > 0 else f"há {-n} dias"

    @app.template_filter("cpf_fmt")
    def cpf_fmt(cpf):
        d = "".join(c for c in str(cpf or "") if c.isdigit())
        return f"{d[:3]}.{d[3:6]}.{d[6:9]}-{d[9:]}" if len(d) == 11 else (cpf or "—")

    @app.template_filter("tel_fmt")
    def tel_fmt(tel):
        d = "".join(c for c in str(tel or "") if c.isdigit())
        if len(d) == 11:
            return f"({d[:2]}) {d[2:7]}-{d[7:]}"
        if len(d) == 10:
            return f"({d[:2]}) {d[2:6]}-{d[6:]}"
        return tel or "—"

    @app.template_filter("iniciais")
    def iniciais(nome):
        partes = [p for p in str(nome or "?").split() if p]
        return (partes[0][0] + (partes[-1][0] if len(partes) > 1 else "")).upper()


def _registrar_erros(app: Flask) -> None:
    mensagens = {
        400: ("Requisição inválida", "Não foi possível processar o que você enviou."),
        403: ("Acesso restrito", "Seu perfil não tem permissão para acessar esta página."),
        404: ("Página não encontrada", "O endereço não existe ou o registro foi removido."),
        413: ("Arquivo muito grande", "O envio ultrapassou o limite de 6 MB."),
        500: ("Algo deu errado", "Tivemos um problema inesperado. Já registramos o erro."),
    }

    def tratar(erro):
        codigo = getattr(erro, "code", 500)
        titulo, texto = mensagens.get(codigo, mensagens[500])
        if codigo == 400 and getattr(erro, "description", None) and "sessão" in erro.description:
            texto = erro.description
        return render_template("erro.html", codigo=codigo, titulo=titulo, texto=texto), codigo

    for codigo in mensagens:
        app.register_error_handler(codigo, tratar)


def _registrar_seguranca_http(app: Flask) -> None:
    csp = (
        "default-src 'self'; img-src 'self' data:; "
        "style-src 'self' https://fonts.googleapis.com; style-src-attr 'unsafe-inline'; "
        "font-src https://fonts.gstatic.com; script-src 'self'; "
        "frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
    )

    @app.after_request
    def cabecalhos(resp):
        resp.headers.setdefault("Content-Security-Policy", csp)
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("Referrer-Policy", "same-origin")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        if g.get("usuario") is not None:  # páginas autenticadas não devem ficar em cache
            resp.headers["Cache-Control"] = "no-store"
        return resp
