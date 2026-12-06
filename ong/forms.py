"""Validação dos formulários. Cada função devolve (dados_limpos, erros)."""
from datetime import date

from . import validators as v
from .constants import DOSES, ESPECIES, PERFIS, PORTES, SEXOS, STATUS_TRATAMENTO, TIPOS_REGISTRO_SAUDE


def _data(form, campo, erros, obrigatoria=False, futura=True, rotulo=None):
    bruto = form.get(campo, "").strip()
    rotulo = rotulo or campo
    if not bruto:
        if obrigatoria:
            erros[campo] = "Informe a data."
        return None
    d = v.parse_data(bruto)
    if d is None:
        erros[campo] = "Data inválida."
        return None
    if not futura and d > date.today():
        erros[campo] = "A data não pode ser no futuro."
        return None
    return d.isoformat()


def animal(form):
    e = {}
    d = {
        "nome": v.texto(form.get("nome"), 60),
        "especie": form.get("especie", ""),
        "raca": v.texto(form.get("raca"), 60) or "SRD",
        "sexo": form.get("sexo", "") or "Não informado",
        "porte": form.get("porte", ""),
        "observacoes": v.texto(form.get("observacoes"), 1000),
    }
    if not d["nome"]:
        e["nome"] = "Informe o nome do animal."
    if d["especie"] not in ESPECIES:
        e["especie"] = "Escolha a espécie."
    if d["sexo"] not in SEXOS:
        e["sexo"] = "Sexo inválido."
    if d["porte"] not in PORTES:
        e["porte"] = "Escolha o porte."
    d["data_nasc"] = _data(form, "data_nasc", e, futura=False)
    d["data_cadastro"] = _data(form, "data_cadastro", e, obrigatoria=True, futura=False) or date.today().isoformat()
    # Dados opcionais do resgate (só usados no cadastro)
    d["resgate_local"] = v.texto(form.get("resgate_local"), 200)
    d["resgate_data"] = _data(form, "resgate_data", e, futura=False)
    d["resgate_condicao"] = v.texto(form.get("resgate_condicao"), 300)
    d["precisa_tratamento"] = form.get("precisa_tratamento") == "1"
    if d["resgate_local"] and not d["resgate_data"] and "resgate_data" not in e:
        d["resgate_data"] = d["data_cadastro"]
    return d, e


def solicitacao(form, exige_animal=False):
    e = {}
    d = {
        "nome_adotante": v.texto(form.get("nome_adotante"), 120),
        "cpf": v.so_digitos(form.get("cpf")),
        "telefone": v.so_digitos(form.get("telefone")),
        "email": v.texto(form.get("email"), 120).lower(),
        "endereco": v.texto(form.get("endereco"), 250),
        "observacoes": v.texto(form.get("observacoes"), 1000),
    }
    if len(d["nome_adotante"]) < 3:
        e["nome_adotante"] = "Informe o nome completo."
    if not v.cpf_valido(d["cpf"]):
        e["cpf"] = "CPF inválido."
    if not v.telefone_valido(d["telefone"]):
        e["telefone"] = "Informe DDD + número."
    if not v.email_valido(d["email"]):
        e["email"] = "E-mail inválido."
    if len(d["endereco"]) < 8:
        e["endereco"] = "Informe o endereço completo (rua, número, bairro, cidade)."
    if exige_animal:
        try:
            d["id_animal"] = int(form.get("id_animal", ""))
        except ValueError:
            e["id_animal"] = "Escolha o animal."
    return d, e


def _profissional_id(form, erros):
    bruto = (form.get("id_profissional") or "").strip()
    if not bruto:
        return None
    try:
        valor = int(bruto)
        if valor < 1:
            raise ValueError
        return valor
    except (TypeError, ValueError):
        erros["id_profissional"] = "Selecione um profissional válido."
        return None


def vacina(form):
    e = {}
    d = {
        "nome_vacina": v.texto(form.get("nome_vacina"), 80),
        "dose": form.get("dose", ""),
        "lote": v.texto(form.get("lote"), 40),
        "veterinario": v.texto(form.get("veterinario"), 80),
        "observacoes": v.texto(form.get("observacoes"), 500),
        "id_profissional": None,
    }
    d["id_profissional"] = _profissional_id(form, e)
    if not d["nome_vacina"]:
        e["nome_vacina"] = "Informe a vacina."
    if d["dose"] and d["dose"] not in DOSES:
        e["dose"] = "Dose inválida."
    d["data_aplicacao"] = _data(form, "data_aplicacao", e, obrigatoria=True, futura=False)
    d["proxima_dose"] = _data(form, "proxima_dose", e)
    if d["data_aplicacao"] and d["proxima_dose"] and d["proxima_dose"] <= d["data_aplicacao"]:
        e["proxima_dose"] = "A próxima dose deve ser depois da aplicação."
    return d, e


def consulta(form):
    e = {}
    d = {
        "veterinario": v.texto(form.get("veterinario"), 80),
        "motivo": v.texto(form.get("motivo"), 200),
        "diagnostico": v.texto(form.get("diagnostico"), 300),
        "observacoes": v.texto(form.get("observacoes"), 800),
        "id_profissional": None,
    }
    d["id_profissional"] = _profissional_id(form, e)
    d["data_consulta"] = _data(form, "data_consulta", e, obrigatoria=True, futura=False)
    if not d["motivo"]:
        e["motivo"] = "Informe o motivo da consulta."
    bruto = form.get("peso_kg", "").strip().replace(",", ".")
    d["peso_kg"] = None
    if bruto:
        try:
            peso = float(bruto)
            if not 0 < peso <= 120:
                raise ValueError
            d["peso_kg"] = round(peso, 2)
        except ValueError:
            e["peso_kg"] = "Informe um peso entre 0,1 e 120 kg."
    d["retorno_em"] = _data(form, "retorno_em", e)
    if d["retorno_em"] and d["data_consulta"] and d["retorno_em"] < d["data_consulta"]:
        e["retorno_em"] = "O retorno não pode ser antes da consulta."
    return d, e


def tratamento(form):
    e = {}
    d = {
        "descricao": v.texto(form.get("descricao"), 150),
        "medicamento": v.texto(form.get("medicamento"), 100),
        "dosagem": v.texto(form.get("dosagem"), 60),
        "frequencia": v.texto(form.get("frequencia"), 60),
        "observacoes": v.texto(form.get("observacoes"), 800),
        "id_profissional": None,
    }
    d["id_profissional"] = _profissional_id(form, e)
    if not d["descricao"]:
        e["descricao"] = "Descreva o tratamento."
    d["data_inicio"] = _data(form, "data_inicio", e, obrigatoria=True, futura=False)
    d["data_fim"] = _data(form, "data_fim", e)
    if d["data_inicio"] and d["data_fim"] and d["data_fim"] < d["data_inicio"]:
        e["data_fim"] = "O término não pode ser antes do início."
    return d, e


def registro_saude(form, tipo):
    erros = {}
    if tipo not in TIPOS_REGISTRO_SAUDE:
        return {}, {"tipo": "Tipo de registro inválido."}
    d = {
        "tipo": tipo,
        "titulo": v.texto(form.get("titulo"), 120),
        "detalhes": v.texto(form.get("detalhes"), 1000),
        "produto": v.texto(form.get("produto"), 120),
        "dosagem": v.texto(form.get("dosagem"), 80),
        "frequencia": v.texto(form.get("frequencia"), 80),
        "resultado": v.texto(form.get("resultado"), 1000),
        "id_profissional": _profissional_id(form, erros),
    }
    d["data_registro"] = _data(form, "data_registro", erros, obrigatoria=True, futura=False)
    d["proxima_data"] = _data(form, "proxima_data", erros)
    if len(d["titulo"]) < 2:
        erros["titulo"] = "Informe o nome ou título do registro."
    if tipo in ("vermifugacao", "medicamento") and not d["produto"]:
        d["produto"] = d["titulo"]
    if tipo == "observacao" and not d["detalhes"]:
        erros["detalhes"] = "Descreva a observação clínica."
    if d["proxima_data"] and d["data_registro"] and d["proxima_data"] <= d["data_registro"]:
        erros["proxima_data"] = "A próxima data deve ser posterior ao registro."
    return d, erros


def usuario_admin(form, criando: bool):
    e = {}
    d = {
        "nome": v.texto(form.get("nome"), 80),
        "email": v.texto(form.get("email"), 120).lower(),
        "tipo": form.get("tipo", ""),
        "cargo": v.texto(form.get("cargo"), 60),
        "status": form.get("status", "ativo"),
        "senha": form.get("senha", ""),
    }
    if len(d["nome"]) < 2:
        e["nome"] = "Informe o nome."
    if not v.email_valido(d["email"]):
        e["email"] = "E-mail inválido."
    if d["tipo"] not in PERFIS:
        e["tipo"] = "Escolha o perfil."
    if d["status"] not in ("ativo", "inativo"):
        e["status"] = "Status inválido."
    if criando or d["senha"]:
        msg = v.senha_forte(d["senha"])
        if msg:
            e["senha"] = msg
    return d, e


def perfil(form):
    e = {}
    d = {
        "nome": v.texto(form.get("nome"), 80),
        "email": v.texto(form.get("email"), 120).lower(),
        "cargo": v.texto(form.get("cargo"), 60),
    }
    if len(d["nome"]) < 2:
        e["nome"] = "Informe seu nome."
    if not v.email_valido(d["email"]):
        e["email"] = "E-mail inválido."
    return d, e


def troca_senha(form):
    e = {}
    atual, nova = form.get("senha_atual", ""), form.get("nova_senha", "")
    if not atual:
        e["senha_atual"] = "Informe a senha atual."
    msg = v.senha_forte(nova)
    if msg:
        e["nova_senha"] = msg
    elif nova == atual:
        e["nova_senha"] = "A nova senha deve ser diferente da atual."
    elif nova != form.get("confirmar_senha", ""):
        e["confirmar_senha"] = "As senhas não conferem."
    return {"atual": atual, "nova": nova}, e


def status_tratamento(valor):
    return valor if valor in STATUS_TRATAMENTO else None
