#!/usr/bin/env python3
"""Atualiza as páginas das disciplinas com os dados de um semestre letivo.

Uso (na raiz do repositório):

    python3 scripts/atualizar_semestre.py 2027.1

Lê grade/horarios-<SEMESTRE>.md e, para cada disciplina:
  - troca o selo "Página atualizada em ..." logo abaixo do título;
  - reescreve a seção "Em <SEMESTRE>" (professores, turma e salas).
Também atualiza a tabela de professores nos READMEs de semestre e das optativas.

Só mexe no que fica entre os marcadores <!-- ...:inicio --> e <!-- ...:fim -->,
então o resto do texto (ementa, dicas etc.) é preservado.
"""
import re
import sys
import unicodedata
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PASTAS_SEMESTRE = [f"s{n:02d}" for n in range(1, 11)]


def normaliza(texto):
    texto = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", texto.lower()).strip()


def le_horarios(semestre):
    arquivo = RAIZ / "grade" / f"horarios-{semestre}.md"
    if not arquivo.exists():
        sys.exit(f"Não achei {arquivo.relative_to(RAIZ)}. Crie esse arquivo primeiro.")
    turmas = []
    periodo = turma = None
    for linha in arquivo.read_text(encoding="utf-8").splitlines():
        m = re.match(r"## (\d+)º período \(([^)]+)\)", linha)
        if m:
            periodo, turma = int(m.group(1)), m.group(2)
            continue
        if periodo is None or not linha.startswith("| ") or linha.startswith("| Disciplina") or linha.startswith("|---"):
            continue
        celulas = [c.strip() for c in linha.strip().strip("|").split("|")]
        if len(celulas) < 3:
            continue
        nome_cel, professores, salas = celulas[:3]
        m = re.match(r"(.+?)\s*\(([^,)]+)(?:,[^)]*)?\)\s*$", nome_cel)
        nome, sigla = (m.group(1), m.group(2).strip()) if m else (nome_cel, "")
        turmas.append({"nome": nome, "sigla": sigla, "professores": professores,
                       "salas": salas, "periodo": periodo, "turma": turma})
    return turmas


def disciplinas():
    for pasta in PASTAS_SEMESTRE + ["optativas"]:
        for readme in sorted((RAIZ / pasta).glob("*/README.md")):
            texto = readme.read_text(encoding="utf-8")
            titulo = re.sub(r"\s*\([^)]*\)\s*$", "", texto.splitlines()[0].lstrip("# ").strip())
            m = re.search(r"\*\*Sigla no horário\*\* \| ([^|]+) \|", texto)
            yield readme, titulo, (m.group(1).strip() if m else "")


def acha_turma(turmas, titulo, sigla):
    for t in turmas:
        if sigla and t["sigla"] == sigla:
            return t
    for t in turmas:
        if normaliza(t["nome"]) == normaliza(titulo):
            return t
    return None


def troca_bloco(texto, chave, novo, ancora_depois_de=None, ancora_antes_de=None):
    ini, fim = f"<!-- {chave}:inicio -->", f"<!-- {chave}:fim -->"
    bloco = f"{ini}\n{novo.strip()}\n{fim}"
    padrao = re.compile(re.escape(ini) + r".*?" + re.escape(fim), re.S)
    if padrao.search(texto):
        return padrao.sub(lambda _: bloco, texto)
    if ancora_antes_de:
        m = re.search(ancora_antes_de, texto, re.M)
        if m:
            return texto[:m.start()] + bloco + "\n\n" + texto[m.start():]
    if ancora_depois_de:
        m = re.search(ancora_depois_de, texto, re.M)
        if m:
            return texto[:m.end()] + "\n\n" + bloco + texto[m.end():]
    return texto.rstrip() + "\n\n" + bloco + "\n"


def selo(semestre, prefixo):
    return (f"> 📅 **Página atualizada em {semestre}.** Professores e turmas mudam a cada semestre: "
            f"confira o [horário de {semestre}]({prefixo}grade/horarios-{semestre}.md).")


def secao_oferta(semestre, turma, prefixo):
    if turma is None:
        return (f"## Em {semestre}\n\n"
                f"Sem turma regular no [horário de {semestre}]({prefixo}grade/horarios-{semestre}.md). "
                "Confira a oferta no Q-Acadêmico ou com a coordenação.")
    profs = turma["professores"].replace("; ", "<br>")
    return (f"## Em {semestre}\n\n"
            "| | |\n|---|---|\n"
            f"| **Professor(es)** | {profs} |\n"
            f"| **Turma** | `{turma['turma']}` ({turma['periodo']}º período, manhã) |\n"
            f"| **Salas** | {turma['salas']} |\n\n"
            f"Dias e horários: [horário de {semestre}]({prefixo}grade/horarios-{semestre}.md).")


def main():
    if len(sys.argv) != 2 or not re.fullmatch(r"\d{4}\.[12]", sys.argv[1]):
        sys.exit("Uso: python3 scripts/atualizar_semestre.py AAAA.S   (ex.: 2027.1)")
    semestre = sys.argv[1]
    turmas = le_horarios(semestre)
    usadas, por_pasta = set(), {}

    for readme, titulo, sigla in disciplinas():
        turma = acha_turma(turmas, titulo, sigla)
        if turma:
            usadas.add(id(turma))
        texto = readme.read_text(encoding="utf-8")
        texto = troca_bloco(texto, "semestre", selo(semestre, "../../"), ancora_depois_de=r"\A# .*$")
        texto = troca_bloco(texto, "oferta", secao_oferta(semestre, turma, "../../"),
                            ancora_antes_de=r"^## Ementa")
        readme.write_text(texto, encoding="utf-8")
        por_pasta.setdefault(readme.parent.parent.name, []).append((readme.parent.name, titulo, turma))

    for pasta, itens in por_pasta.items():
        readme = RAIZ / pasta / "README.md"
        texto = readme.read_text(encoding="utf-8")
        texto = troca_bloco(texto, "semestre", selo(semestre, "../"), ancora_depois_de=r"\A# .*$")
        linhas = [f"## Professores em {semestre}", "",
                  "| Disciplina | Professor(es) | Salas |", "|---|---|---|"]
        for slug, titulo, turma in itens:
            if pasta == "optativas" and turma is None:
                continue
            profs = turma["professores"].replace("; ", "<br>") if turma else "Sem turma"
            salas = turma["salas"] if turma else "–"
            linhas.append(f"| [{titulo}]({slug}/) | {profs} | {salas} |")
        if len(linhas) == 4:
            linhas.append("| _Nenhuma optativa com turma regular neste semestre_ | | |")
        ancora = r"^## Dicas gerais" if pasta != "optativas" else r"^---$"
        texto = troca_bloco(texto, "professores", "\n".join(linhas), ancora_antes_de=ancora)
        readme.write_text(texto, encoding="utf-8")

    sobrou = [f"{t['nome']} ({t['sigla']})" for t in turmas if id(t) not in usadas]
    print(f"{len(turmas)} turmas lidas, {len(turmas) - len(sobrou)} ligadas a uma pasta.")
    if sobrou:
        print("Sem pasta correspondente:", "; ".join(sobrou))


if __name__ == "__main__":
    main()
