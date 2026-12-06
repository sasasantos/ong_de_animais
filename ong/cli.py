"""Comandos de linha de comando: flask --app app <comando>."""
from datetime import date, timedelta
from pathlib import Path

import click

from . import validators as v
from .db import conectar, criar_esquema
from .errors import RegraNegocio


def registrar_comandos(app):
    @app.cli.command("init-db")
    def init_db():
        """Cria (ou completa) as tabelas no banco configurado."""
        conn = conectar(app.config["DATABASE"])
        criar_esquema(conn)
        conn.close()
        click.echo(f"Esquema aplicado em {app.config['DATABASE']}")

    @app.cli.command("create-admin")
    @click.option("--nome", prompt="Nome")
    @click.option("--email", prompt="E-mail")
    @click.password_option("--senha", prompt="Senha", confirmation_prompt=True)
    def create_admin(nome, email, senha):
        """Cria um usuário administrador."""
        from .services import usuarios
        email = email.strip().lower()
        if not v.email_valido(email):
            raise click.ClickException("E-mail inválido.")
        erro = v.senha_forte(senha)
        if erro:
            raise click.ClickException(erro)
        conn = conectar(app.config["DATABASE"])
        try:
            usuarios.criar(conn, nome.strip(), email, senha, tipo="admin", cargo="Administrador")
            conn.commit()
        except RegraNegocio as e:
            raise click.ClickException(str(e))
        finally:
            conn.close()
        click.echo(f"Administrador {email} criado.")

    @app.cli.command("ensure-admin")
    @click.option("--nome", default="Administrador PetZEN", show_default=True)
    @click.option("--email", default="admin@petzen.org", show_default=True)
    @click.option("--senha", prompt=True, hide_input=True, confirmation_prompt=True)
    def ensure_admin(nome, email, senha):
        """Garante um administrador ativo com esta senha (cria ou redefine; não apaga dados). Serve também para recuperar o acesso."""
        from .services import usuarios
        email = email.strip().lower()
        if not v.email_valido(email):
            raise click.ClickException("E-mail inválido.")
        erro = v.senha_forte(senha)
        if erro:
            raise click.ClickException(erro)
        conn = conectar(app.config["DATABASE"])
        try:
            existente = conn.execute("SELECT id_usuario FROM usuarios WHERE email = ?", (email,)).fetchone()
            if existente:
                conn.execute(
                    """UPDATE usuarios SET senha_hash=?, tipo='admin', status='ativo', exigir_troca_senha=0,
                              sessao_versao=sessao_versao+1 WHERE id_usuario=?""",
                    (usuarios.hash_senha(senha), existente[0]))
                click.echo(f"Administrador existente {email}: senha redefinida e conta ativada.")
            else:
                usuarios.criar(conn, nome.strip(), email, senha, tipo="admin", cargo="Administrador")
                click.echo(f"Administrador {email} criado.")
            conn.commit()
        finally:
            conn.close()

    @app.cli.command("migrate-legacy")
    @click.argument("origem", type=click.Path(exists=True, dir_okay=False))
    @click.option("--destino", default=None, help="Padrão: o banco configurado (instance/ong.db).")
    @click.option("--admin", "admin_email", default=None, help="E-mail do usuário que será Administrador.")
    def migrate_legacy(origem, destino, admin_email):
        """Converte o banco antigo (ong de animais.db) para o esquema novo, sem alterar o original."""
        from .legacy import migrar
        destino = destino or app.config["DATABASE"]
        try:
            for linha in migrar(origem, destino, admin_email):
                click.echo(" • " + linha)
        except (FileExistsError, FileNotFoundError, ValueError) as e:
            raise click.ClickException(str(e))
        click.echo(f"\nPronto. Novo banco em: {destino}")

    @app.cli.command("seed-demo")
    @click.option("--append", is_flag=True, help="Acrescenta exemplos ausentes sem apagar nem alterar dados existentes.")
    def seed_demo(append):
        """Popula animais, saúde e adoções de exemplo (use só em ambiente de teste/demonstração)."""
        from .services import adocoes, animais, profissionais, saude

        conn = conectar(app.config["DATABASE"])
        hoje = date.today()
        d = lambda dias: (hoje - timedelta(days=dias)).isoformat()
        base = [
            ("Thor", "Cachorro", "Labrador", "Macho", "Grande", 900, 120, "Dócil e brincalhão. Adora bolinha."),
            ("Mel", "Cachorro", "SRD", "Fêmea", "Médio", 540, 90, "Tranquila, ótima com crianças."),
            ("Luna", "Gato", "Siamês", "Fêmea", "Pequeno", 400, 60, "Carinhosa e curiosa."),
            ("Bolinha", "Cachorro", "Poodle", "Macho", "Pequeno", 1500, 45, "Calmo, ideal para apartamento."),
            ("Mimi", "Gato", "SRD", "Fêmea", "Pequeno", 200, 30, "Filhote cheia de energia."),
            ("Rex", "Cachorro", "Pastor Alemão", "Macho", "Grande", 1100, 25, "Precisa de espaço e passeios diários."),
            ("Nina", "Gato", "Angorá", "Fêmea", "Pequeno", 700, 200, "Dormideira, gosta de colo."),
            ("Pipoca", "Cachorro", "Beagle", "Fêmea", "Médio", 300, 15, "Muito sociável."),
            ("Tom", "Gato", "SRD", "Macho", "Pequeno", 800, 80, "Independente e elegante."),
            ("Zeca", "Cachorro", "SRD", "Macho", "Médio", 2000, 150, "Veterano sereno, procura um lar tranquilo."),
            ("Nuvem", "Outro", "Coelho Mini Lop", "Fêmea", "Pequeno", 500, 12, "Coelha calma; gosta de feno e espaços seguros."),
            ("Kiwi", "Outro", "Calopsita", "Macho", "Pequeno", 730, 8, "Ave curiosa; acostumada a interação tranquila."),
            ("Bento", "Cachorro", "SRD", "Macho", "Pequeno", 110, 5, "Filhote dócil em avaliação inicial."),
            ("Amora", "Gato", "SRD", "Fêmea", "Médio", 620, 10, "Gata sociável, gosta de brincadeiras."),
            ("Pingo", "Cachorro", "Beagle", "Macho", "Pequeno", 120, 4, "Filhote curioso; está aprendendo a passear na guia."),
            ("Frida", "Gato", "SRD", "Fêmea", "Pequeno", 950, 18, "Gata tranquila, em adaptação e acompanhamento dermatológico."),
            ("Dengo", "Outro", "Coelho Mini Rex", "Macho", "Pequeno", 400, 7, "Coelho sociável; dieta acompanhada pela equipe."),
            ("Jade", "Outro", "Periquito-australiano", "Fêmea", "Pequeno", 290, 3, "Ave resgatada; está em quarentena e avaliação inicial."),
        ]
        nomes_append = {"Nuvem", "Kiwi", "Bento", "Amora", "Pingo", "Frida", "Dengo", "Jade"}
        profissionais_demo = [
            {"nome": "Dra. Helena Carvalho", "especialidade": "Clínica de pequenos animais", "tipo_registro": "CRMV", "registro": "12345-SP", "telefone": "(11) 4000-1001", "disponibilidade": "Disponível", "status": "ativo"},
            {"nome": "Dr. Paulo Nogueira", "especialidade": "Clínica e cirurgia", "tipo_registro": "CRMV", "registro": "23456-SP", "telefone": "(11) 4000-1002", "disponibilidade": "Parcial", "status": "ativo"},
            {"nome": "Dra. Camila Reis", "especialidade": "Medicina felina", "tipo_registro": "CRMV", "registro": "34567-SP", "telefone": "(11) 4000-1003", "disponibilidade": "Disponível", "status": "ativo"},
            {"nome": "Dr. André Lima", "especialidade": "Animais silvestres e não convencionais", "tipo_registro": "CRMV", "registro": "45678-SP", "telefone": "(11) 4000-1004", "disponibilidade": "Parcial", "status": "ativo"},
            {"nome": "Dra. Sofia Martins", "especialidade": "Diagnóstico laboratorial", "tipo_registro": "CRMV", "registro": "56789-SP", "telefone": "(11) 4000-1005", "disponibilidade": "Disponível", "status": "ativo"},
            {"nome": "Dr. Rodrigo Prado", "especialidade": "Ortopedia e reabilitação", "tipo_registro": "CRMV", "registro": "67890-SP", "telefone": "(11) 4000-1006", "disponibilidade": "Parcial", "status": "ativo"},
            {"nome": "Dra. Beatriz Fernandes", "especialidade": "Comportamento animal", "tipo_registro": "CRMV", "registro": "78901-SP", "telefone": "(11) 4000-1007", "disponibilidade": "Disponível", "status": "ativo"},
            {"nome": "Dra. Ana Luiza Costa", "especialidade": "Nutrição veterinária", "tipo_registro": "CRMV", "registro": "89012-SP", "telefone": "(11) 4000-1008", "disponibilidade": "Indisponível", "status": "ativo"},
            {"nome": "Dr. Felipe Moraes", "especialidade": "Odontologia veterinária", "tipo_registro": "CRMV", "registro": "90123-SP", "telefone": "(11) 4000-1009", "disponibilidade": "Disponível", "status": "ativo"},
        ]
        ids = {}
        try:
            conn.execute("BEGIN")
            if not append and conn.execute("SELECT COUNT(*) FROM animais").fetchone()[0]:
                raise click.ClickException("O banco já tem animais; seed cancelado para não duplicar dados. Use --append para acrescentar somente exemplos ausentes.")

            profissionais_criados = 0
            profissionais_reutilizados = 0
            profissionais_ativos = []
            for dados in profissionais_demo:
                existente = conn.execute(
                    "SELECT id_profissional, status FROM profissionais_saude WHERE tipo_registro=? AND registro=?",
                    (dados["tipo_registro"], dados["registro"]),
                ).fetchone()
                if existente:
                    id_profissional = existente["id_profissional"]
                    profissionais_reutilizados += 1
                    if existente["status"] == "ativo":
                        profissionais_ativos.append(id_profissional)
                else:
                    id_profissional = profissionais.criar(conn, dados)
                    profissionais_criados += 1
                    profissionais_ativos.append(id_profissional)

            # Em bancos com registros de demonstração inativos, preserve-os e complete
            # uma lista ativa para os serviços de saúde, que rejeitam profissionais inativos.
            indice = 1
            while len(profissionais_ativos) < 4:
                registro = f"DEMO-{indice:03d}"
                indice += 1
                existe = conn.execute(
                    "SELECT 1 FROM profissionais_saude WHERE tipo_registro='CRMV' AND registro=?",
                    (registro,),
                ).fetchone()
                if existe:
                    continue
                dados = {"nome": f"Profissional Demonstração {indice:03d}", "especialidade": "Clínica veterinária",
                         "tipo_registro": "CRMV", "registro": registro, "telefone": "(11) 4000-1099",
                         "disponibilidade": "Disponível", "status": "ativo"}
                profissionais_ativos.append(profissionais.criar(conn, dados))
                profissionais_criados += 1

            if append:
                selecionados = [animal for animal in base if animal[0] in nomes_append]
            else:
                selecionados = base
            animais_criados = 0
            nomes_animais_novos = set()
            for nome, esp, raca, sexo, porte, idade_dias, cad_dias, obs in selecionados:
                existente = conn.execute(
                    "SELECT id_animal FROM animais WHERE nome = ? COLLATE NOCASE", (nome,)
                ).fetchone()
                if existente:
                    ids[nome] = existente["id_animal"]
                    continue
                dados = {"nome": nome, "especie": esp, "raca": raca, "sexo": sexo, "porte": porte,
                         "data_nasc": d(idade_dias), "data_cadastro": d(cad_dias), "observacoes": obs,
                         "resgate_local": ["Rua das Acácias", "Praça Central", "Av. Brasil", "Terreno baldio"][animais_criados % 4],
                         "resgate_data": d(cad_dias), "resgate_condicao": "Magro, mas saudável" if animais_criados % 2 else "Machucado leve",
                         "precisa_tratamento": False}
                # cada animal de demonstração tem seu próprio retrato ilustrado
                foto_demo = f"petzen-{nome.lower()}.webp"
                if not (Path(__file__).resolve().parent.parent / "static" / "uploads" / "animais" / foto_demo).exists():
                    foto_demo = None
                ids[nome] = animais.criar(conn, dados, foto_demo, None)
                animais_criados += 1
                nomes_animais_novos.add(nome)

            if not append:
                # Saúde: dose, lote, peso e retorno; cada evento aponta para profissional ativo.
                def vac(**k):
                    return {"dose": "", "lote": "", "proxima_dose": None, "veterinario": "", "observacoes": "", **k}

                def con(**k):
                    return {"veterinario": "", "diagnostico": "", "observacoes": "", "peso_kg": None, "retorno_em": None, **k}

                for nome in ("Thor", "Mel", "Luna", "Bolinha", "Pipoca"):
                    especie = "Gato" if nome == "Luna" else "Cachorro"
                    saude.registrar_vacina(conn, ids[nome], vac(nome_vacina="V4 (quádrupla felina)" if especie == "Gato" else "V10 (déctupla)", dose="1ª dose", lote="L-" + nome[:2].upper(), data_aplicacao=d(40), proxima_dose=d(-20), id_profissional=profissionais_ativos[0]), None)
                    saude.registrar_vacina(conn, ids[nome], vac(nome_vacina="Antirrábica", dose="Dose única", lote="R-5521", data_aplicacao=d(30), proxima_dose=d(-335), id_profissional=profissionais_ativos[1]), None)
                saude.registrar_vacina(conn, ids["Mimi"], vac(nome_vacina="V4 (quádrupla felina)", dose="2ª dose", lote="L-MI", data_aplicacao=d(25), proxima_dose=d(-3), id_profissional=profissionais_ativos[2]), None)
                saude.registrar_vacina(conn, ids["Zeca"], vac(nome_vacina="Antirrábica", dose="Reforço anual", data_aplicacao=d(380), proxima_dose=d(15), observacoes="Reforço anual em atraso", id_profissional=profissionais_ativos[1]), None)
                saude.registrar_consulta(conn, ids["Thor"], con(data_consulta=d(35), motivo="Check-up de rotina", diagnostico="Saudável", peso_kg=28.4, retorno_em=d(-10), id_profissional=profissionais_ativos[0]), None)
                saude.registrar_consulta(conn, ids["Mel"], con(data_consulta=d(20), motivo="Vermifugação", peso_kg=14.2, retorno_em=d(-25), id_profissional=profissionais_ativos[2]), None)
                saude.registrar_consulta(conn, ids["Rex"], con(data_consulta=d(5), motivo="Ferida na pata", diagnostico="Infecção superficial", observacoes="Retorno em 7 dias", peso_kg=31.0, retorno_em=d(-2), id_profissional=profissionais_ativos[1]), None)
                saude.registrar_consulta(conn, ids["Nuvem"], con(data_consulta=d(4), motivo="Avaliação de animal não convencional", diagnostico="Bom estado geral", peso_kg=1.8, retorno_em=d(-35), id_profissional=profissionais_ativos[3]), None)
                saude.registrar_tratamento(conn, ids["Rex"], {"descricao": "Cicatrização da pata", "medicamento": "Amoxicilina", "dosagem": "250 mg", "frequencia": "12 em 12 h", "data_inicio": d(5), "data_fim": None, "observacoes": "", "id_profissional": profissionais_ativos[1]}, None)

            # Registros adicionais de saúde são seguros para repetição: não sobrescrevem
            # registros existentes e a chave lógica usada para o skip é (animal,tipo,título).
            if append:
                registros_demo = [
                    ("Bento", "vermifugacao", "Vermifugação inicial", 3, "Orientação conforme peso; repetir segundo protocolo.", "Pamoato de pirantel", "Dose conforme peso", "Dose única", "", -27, 0),
                    ("Nuvem", "exame", "Avaliação clínica de entrada", 3, "Auscultação e avaliação odontológica.", "", "", "", "Sem alterações relevantes", -30, 3),
                    ("Amora", "medicamento", "Suplementação prescrita", 2, "Administrar junto à alimentação.", "Suplemento vitamínico", "1 ml", "1 vez ao dia por 7 dias", "", None, 2),
                    ("Kiwi", "observacao", "Adaptação ao novo ambiente", 1, "Manter ambiente calmo e oferecer enriquecimento ambiental.", "", "", "", "Ativo e alimentando-se normalmente", None, 3),
                    ("Pingo", "vermifugacao", "Vermifugação de filhote", 2, "Repetir conforme protocolo definido pela veterinária.", "Pirantel", "Dose conforme peso", "Dose única", "", -28, 0),
                    ("Frida", "exame", "Raspado dermatológico", 4, "Amostra coletada para investigação de irritação na pele.", "", "", "", "Sem evidência de ectoparasitas", -14, 8),
                    ("Dengo", "medicamento", "Suplementação nutricional", 2, "Misturar a pequena quantidade à alimentação habitual.", "Suplemento de fibras", "0,5 ml", "1 vez ao dia por 10 dias", "", None, 7),
                    ("Jade", "observacao", "Avaliação de adaptação", 1, "Manter rotina tranquila e monitorar ingestão de água e alimento.", "", "", "", "Ativa, sem alterações respiratórias", None, 6),
                ]
            else:
                registros_demo = [
                    ("Mel", "vermifugacao", "Vermifugação preventiva", 15, "Protocolo de rotina conforme avaliação veterinária.", "Pirantel", "Dose conforme peso", "Dose única", "", -75, 2),
                    ("Nuvem", "exame", "Avaliação clínica de entrada", 12, "Auscultação e avaliação odontológica.", "", "", "", "Sem alterações relevantes", -30, 3),
                    ("Rex", "medicamento", "Antibiótico para ferida", 5, "Prescrição vinculada ao tratamento em andamento.", "Amoxicilina", "250 mg", "12 em 12 h", "", None, 1),
                    ("Kiwi", "observacao", "Adaptação ao novo ambiente", 2, "Manter ambiente calmo e oferecer enriquecimento ambiental.", "", "", "", "Ativo e alimentando-se normalmente", None, 3),
                    ("Bento", "vermifugacao", "Vermifugação inicial", 3, "Orientação conforme peso; repetir segundo protocolo.", "Pamoato de pirantel", "Dose conforme peso", "Dose única", "", -27, 0),
                    ("Amora", "medicamento", "Suplementação prescrita", 2, "Administrar junto à alimentação.", "Suplemento vitamínico", "1 ml", "1 vez ao dia por 7 dias", "", None, 2),
                    ("Pingo", "vermifugacao", "Vermifugação de filhote", 2, "Repetir conforme protocolo definido pela veterinária.", "Pirantel", "Dose conforme peso", "Dose única", "", -28, 0),
                    ("Frida", "exame", "Raspado dermatológico", 4, "Amostra coletada para investigação de irritação na pele.", "", "", "", "Sem evidência de ectoparasitas", -14, 8),
                    ("Dengo", "medicamento", "Suplementação nutricional", 2, "Misturar a pequena quantidade à alimentação habitual.", "Suplemento de fibras", "0,5 ml", "1 vez ao dia por 10 dias", "", None, 7),
                    ("Jade", "observacao", "Avaliação de adaptação", 1, "Manter rotina tranquila e monitorar ingestão de água e alimento.", "", "", "", "Ativa, sem alterações respiratórias", None, 6),
                ]
            registros_criados = 0
            for nome, tipo, titulo, dias, detalhes, produto, dosagem, frequencia, resultado, proxima, indice_prof in registros_demo:
                if append and nome not in nomes_animais_novos:
                    continue
                id_animal = ids[nome]
                existe = conn.execute(
                    "SELECT 1 FROM registros_saude WHERE id_animal=? AND tipo=? AND titulo=?",
                    (id_animal, tipo, titulo),
                ).fetchone()
                if existe:
                    continue
                saude.registrar_registro(conn, id_animal, {
                    "tipo": tipo, "titulo": titulo, "data_registro": d(dias), "detalhes": detalhes,
                    "produto": produto, "dosagem": dosagem, "frequencia": frequencia,
                    "resultado": resultado, "proxima_data": d(proxima) if proxima is not None else None,
                    "id_profissional": profissionais_ativos[indice_prof],
                }, None)
                registros_criados += 1

            if not append:
                # Mantém os fluxos de adoção: Nina em análise; Tom adotado; Thor com solicitação pendente.
                sol_nina = adocoes.criar_solicitacao(conn, {"id_animal": ids["Nina"], "nome_adotante": "Carla Mendes", "cpf": "52998224725", "telefone": "11987654321", "email": "carla@example.com", "endereco": "Rua das Flores, 120, Cajamar - SP", "observacoes": "Já tenho outro gato."}, "site", None)
                adm = {"id_usuario": None, "tipo": "admin", "nome": "Equipe PetZEN"}
                adocoes.mudar_status(conn, sol_nina, "em_analise", adm, "Visita agendada.")
                sol_tom = adocoes.criar_solicitacao(conn, {"id_animal": ids["Tom"], "nome_adotante": "Rafael Souza", "cpf": "11144477735", "telefone": "11912345678", "email": "rafael@example.com", "endereco": "Av. Central, 45, Jordanésia, Cajamar - SP", "observacoes": ""}, "site", None)
                for novo in ("em_analise", "aprovada"):
                    adocoes.mudar_status(conn, sol_tom, novo, adm, "")
                adocoes.mudar_status(conn, sol_tom, "concluida", adm, "Entrega com termo assinado.", data_adocao=d(10), responsavel_entrega="Equipe PetZEN")
                adocoes.criar_solicitacao(conn, {"id_animal": ids["Thor"], "nome_adotante": "Juliana Prado", "cpf": "39053344705", "telefone": "11955554444", "email": "ju@example.com", "endereco": "Rua Verde, 300, Cajamar - SP", "observacoes": "Tenho quintal grande."}, "site", None)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

        click.echo(
            f"Seed concluído: {animais_criados} animais novos, {profissionais_criados} profissionais novos "
            f"({profissionais_reutilizados} reutilizados) e {registros_criados} registros extras de saúde novos."
        )
        if append:
            click.echo("Modo --append: pode ser repetido; exemplos e registros já presentes são ignorados. Para o seed completo em banco vazio, execute sem --append.")
        else:
            click.echo("Incluídos também vacinas, consultas, tratamento e solicitações de adoção. Use --append para acrescentar exemplos ausentes sem limpar dados existentes.")
