"""Regras e consultas para o cadastro de profissionais de saúde."""
from ..errors import RegraNegocio

TIPOS_REGISTRO = ("CRMV", "CRM", "CRBio", "Outro")
DISPONIBILIDADES = ("Disponível", "Parcial", "Indisponível")
STATUS = ("ativo", "inativo")


_CAMPOS = ("nome", "especialidade", "tipo_registro", "registro", "telefone", "disponibilidade", "status")


def listar(db):
    """Retorna todos os profissionais, ativos e inativos, em ordem alfabética."""
    return db.execute(
        """SELECT id_profissional, nome, especialidade, tipo_registro, registro,
                  telefone, disponibilidade, status, criado_em
           FROM profissionais_saude
           ORDER BY CASE status WHEN 'ativo' THEN 0 ELSE 1 END, nome COLLATE NOCASE, id_profissional"""
    ).fetchall()


def obter(db, id_profissional: int):
    return db.execute(
        "SELECT * FROM profissionais_saude WHERE id_profissional = ?", (id_profissional,)
    ).fetchone()


def validar(dados):
    """Normaliza os campos e devolve (dados_limpos, erros_por_campo)."""
    limpos = {campo: (dados.get(campo) or "").strip() for campo in _CAMPOS}
    erros = {}

    if len(limpos["nome"]) < 2:
        erros["nome"] = "Informe um nome com pelo menos 2 caracteres."
    elif len(limpos["nome"]) > 100:
        erros["nome"] = "O nome deve ter no máximo 100 caracteres."

    if not limpos["especialidade"]:
        erros["especialidade"] = "Informe a especialidade."
    elif len(limpos["especialidade"]) > 80:
        erros["especialidade"] = "A especialidade deve ter no máximo 80 caracteres."

    if limpos["tipo_registro"] not in TIPOS_REGISTRO:
        erros["tipo_registro"] = "Selecione um tipo de registro válido."
    if len(limpos["registro"]) > 40:
        erros["registro"] = "O registro deve ter no máximo 40 caracteres."
    if len(limpos["telefone"]) > 30:
        erros["telefone"] = "O telefone deve ter no máximo 30 caracteres."
    if limpos["disponibilidade"] not in DISPONIBILIDADES:
        erros["disponibilidade"] = "Selecione uma disponibilidade válida."
    if limpos["status"] not in STATUS:
        erros["status"] = "Selecione um status válido."
    return limpos, erros


def _verificar_registro_unico(db, dados, id_profissional=None):
    if not dados["registro"]:
        return
    sql = "SELECT 1 FROM profissionais_saude WHERE tipo_registro = ? AND registro = ?"
    params = [dados["tipo_registro"], dados["registro"]]
    if id_profissional is not None:
        sql += " AND id_profissional <> ?"
        params.append(id_profissional)
    if db.execute(sql, params).fetchone():
        raise RegraNegocio("Já existe um profissional com este tipo e número de registro.")


def criar(db, dados: dict) -> int:
    dados, erros = validar(dados)
    if erros:
        raise RegraNegocio(next(iter(erros.values())))
    _verificar_registro_unico(db, dados)
    cur = db.execute(
        """INSERT INTO profissionais_saude
           (nome, especialidade, tipo_registro, registro, telefone, disponibilidade, status)
           VALUES (:nome, :especialidade, :tipo_registro, :registro, :telefone, :disponibilidade, :status)""",
        dados,
    )
    return cur.lastrowid


def atualizar(db, id_profissional: int, dados: dict) -> None:
    if not obter(db, id_profissional):
        raise RegraNegocio("Profissional não encontrado.")
    dados, erros = validar(dados)
    if erros:
        raise RegraNegocio(next(iter(erros.values())))
    _verificar_registro_unico(db, dados, id_profissional)
    db.execute(
        """UPDATE profissionais_saude
           SET nome = :nome, especialidade = :especialidade, tipo_registro = :tipo_registro,
               registro = :registro, telefone = :telefone, disponibilidade = :disponibilidade,
               status = :status
           WHERE id_profissional = :id_profissional""",
        {**dados, "id_profissional": id_profissional},
    )


def trocar_status(db, id_profissional: int) -> str:
    """Alterna ativo/inativo e retorna o novo status."""
    profissional = obter(db, id_profissional)
    if not profissional:
        raise RegraNegocio("Profissional não encontrado.")
    novo_status = "inativo" if profissional["status"] == "ativo" else "ativo"
    db.execute(
        "UPDATE profissionais_saude SET status = ? WHERE id_profissional = ?",
        (novo_status, id_profissional),
    )
    return novo_status
