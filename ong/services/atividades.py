def registrar(db, id_usuario, acao: str, entidade: str, id_entidade, descricao: str) -> None:
    db.execute(
        "INSERT INTO atividades (id_usuario, acao, entidade, id_entidade, descricao) VALUES (?,?,?,?,?)",
        (id_usuario, acao, entidade, id_entidade, descricao),
    )


def recentes(db, limite: int = 8, id_usuario: int | None = None):
    sql = """SELECT a.*, u.nome AS usuario_nome FROM atividades a
             LEFT JOIN usuarios u ON u.id_usuario = a.id_usuario"""
    params: list = []
    if id_usuario:
        sql += " WHERE a.id_usuario = ?"
        params.append(id_usuario)
    sql += " ORDER BY a.criado_em DESC, a.id_atividade DESC LIMIT ?"
    params.append(limite)
    return db.execute(sql, params).fetchall()
