"""Única fonte de verdade para o status do animal.

O status é DERIVADO dos registros, nunca digitado à mão. Prioridade:
adotado > em tratamento > em processo de adoção > disponível.
"""


def calcular_status(db, id_animal: int) -> str:
    r = db.execute(
        """SELECT
             EXISTS(SELECT 1 FROM adocoes WHERE id_animal = :i)                             AS adotado,
             EXISTS(SELECT 1 FROM tratamentos WHERE id_animal = :i AND status = 'em_andamento') AS tratando,
             EXISTS(SELECT 1 FROM solicitacoes_adocao
                     WHERE id_animal = :i AND status IN ('em_analise','aprovada'))             AS em_processo""",
        {"i": id_animal},
    ).fetchone()
    if r["adotado"]:
        return "adotado"
    if r["tratando"]:
        return "em_tratamento"
    if r["em_processo"]:
        return "em_processo"
    return "disponivel"


def recalcular_status(db, id_animal: int) -> str:
    novo = calcular_status(db, id_animal)
    db.execute("UPDATE animais SET status = ? WHERE id_animal = ?", (novo, id_animal))
    return novo
