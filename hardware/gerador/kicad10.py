"""Passa os esquemas gerados para o formato do KiCad 10.

O kiutils só escreve o formato do KiCad 7 e lê mal as bibliotecas do KiCad 10 (perde
o `(hide yes)` dos campos e dos nomes dos pinos, e as propriedades `private`). Por isso:
  1. o kicad-cli converte cada folha para o formato do KiCad 10 (`sch upgrade`);
  2. cada símbolo guardado no esquema (lib_symbols) é trocado pelo texto exato da
     biblioteca do KiCad 10, já sem `extends`, como o KiCad o guarda.
Assim o ERC não acusa `lib_symbol_mismatch` e o desenho fica igual ao da biblioteca.
"""
import os
import re
import shutil
import subprocess

AQUI = os.path.dirname(os.path.abspath(__file__))
LIB_PROJETO = os.path.join(AQUI, '..', 'lib', 'laset.kicad_sym')
KICAD_LIBS = os.environ.get('KICAD10_SYMBOL_DIR', '/usr/share/kicad/symbols')


def kicad_cli():
    cli = os.environ.get('KICAD_CLI') or shutil.which('kicad-cli')
    if not cli:
        raise SystemExit('kicad-cli não encontrado: correr na "KiCad 10.0 Command Prompt" '
                         'ou definir KICAD_CLI com o caminho do kicad-cli')
    return cli


def versao_cli():
    return subprocess.run([kicad_cli(), 'version'], capture_output=True, text=True).stdout.strip()


def _fim(t, i):
    """Índice a seguir ao parêntese que fecha o bloco que começa em t[i] == '('."""
    n, dentro = 0, False
    while i < len(t):
        c = t[i]
        if dentro:
            if c == '\\':
                i += 1
            elif c == '"':
                dentro = False
        elif c == '"':
            dentro = True
        elif c == '(':
            n += 1
        elif c == ')':
            n -= 1
            if n == 0:
                return i + 1
        i += 1
    raise ValueError('bloco por fechar')


def _filhos(bloco):
    """Blocos filhos de primeiro nível: lista de (etiqueta, texto)."""
    out, i = [], 1
    while True:
        i = bloco.find('(', i)
        if i < 0:
            return out
        j = _fim(bloco, i)
        out.append((re.match(r'\((\S+)', bloco[i:j]).group(1), bloco[i:j]))
        i = j


def _cabeca(bloco):
    """Texto até ao primeiro filho, ex. '(symbol "Nome"'."""
    return bloco[:bloco.index('(', 1)].rstrip()


_cache = {}


def _simbolos_lib(nick):
    if nick not in _cache:
        path = LIB_PROJETO if nick == 'laset' else os.path.join(KICAD_LIBS, nick + '.kicad_sym')
        t = open(path, encoding='utf-8').read()
        d = {}
        for m in re.finditer(r'\n\t\(symbol "([^"]+)"', t):
            i = m.start() + 2
            d[m.group(1)] = t[i:_fim(t, i)]
        _cache[nick] = d
    return _cache[nick]


def _achatar(nick, nome):
    """Símbolo da biblioteca sem `extends`: desenho do pai com os campos do filho."""
    lib = _simbolos_lib(nick)
    s = lib[nome]
    filhos = _filhos(s)
    pai = dict(filhos).get('extends')
    if not pai:
        return s
    nome_pai = re.match(r'\(extends "([^"]+)"', pai).group(1)
    base = _achatar(nick, nome_pai)
    proprios = [(k, v) for k, v in filhos if k != 'extends']
    etiquetas = {k for k, _ in proprios}
    partes = []
    for k, v in _filhos(base):
        if k == 'property':
            continue  # os campos vêm todos do filho
        if k == 'symbol':
            v = v.replace('(symbol "%s_' % nome_pai, '(symbol "%s_' % nome, 1)
        elif k in etiquetas:
            v = [w for kk, w in proprios if kk == k][0]
        partes.append((k, v))
    campos = [v for k, v in proprios if k == 'property']
    outros = [v for k, v in proprios if k not in ('property',) and k not in {kk for kk, _ in partes}]
    # ordem do KiCad: opções, campos, unidades
    corpo = [v for k, v in partes if k != 'symbol'] + outros + campos + [v for k, v in partes if k == 'symbol']
    return '(symbol "%s"\n\t\t' % nome + '\n\t\t'.join(corpo) + '\n\t)'


def _indentar(bloco, n):
    return bloco.replace('\n', '\n' + '\t' * n)


def simbolos_da_biblioteca(ficheiro):
    t = open(ficheiro, encoding='utf-8').read()
    i = t.index('(lib_symbols')
    j = _fim(t, i)
    if not _filhos(t[i:j]):
        return 0
    novos = []
    for k, v in _filhos(t[i:j]):
        lib_id = re.match(r'\(symbol "([^"]+)"', v).group(1)
        nick, nome = lib_id.split(':', 1)
        s = _achatar(nick, nome)
        s = s.replace('(symbol "%s"' % nome, '(symbol "%s"' % lib_id, 1)
        novos.append(_indentar(s, 1))
    t = t[:i] + '(lib_symbols\n\t\t' + '\n\t\t'.join(novos) + '\n\t)' + t[j:]
    open(ficheiro, 'w', encoding='utf-8').write(t)
    return len(novos)


def converter(pasta, ficheiros):
    """Converte para o formato do KiCad 10 e troca os símbolos pelos da biblioteca.

    A raiz primeiro e depois cada folha: o kicad-cli só grava o ficheiro que abre, e as
    instâncias (referências) já estão dentro de cada folha, por isso cada uma converte sozinha.
    """
    cli = kicad_cli()
    for f in ficheiros:
        p = os.path.join(pasta, f)
        r = subprocess.run([cli, 'sch', 'upgrade', '--force', p], capture_output=True, text=True)
        if r.returncode:
            raise SystemExit('kicad-cli sch upgrade %s: %s' % (f, r.stdout + r.stderr))
        simbolos_da_biblioteca(p)
