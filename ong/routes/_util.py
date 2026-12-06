from flask import request


def arg_int(nome: str, padrao: int = 0) -> int:
    try:
        return max(0, int(request.args.get(nome, padrao)))
    except (TypeError, ValueError):
        return padrao


def arg_opcao(nome: str, validos) -> str:
    valor = request.args.get(nome, "")
    return valor if valor in validos else ""


def arg_texto(nome: str, maximo: int = 80) -> str:
    return (request.args.get(nome) or "").strip()[:maximo]
