"""Encaminhamento completo da placa compacta, do zero.

Uso:  python3 rotear.py [passagens]       (precisa do pcbnew, de Java 17 e do Freerouting)

Passos:
  1. pcb.py        disposição nas duas faces, planos e regras
  2. pilha.py      empilhamento JLC04161H-7628
  2b. portas.py    pré-encaminhamento das portas, bootstrap, medição de corrente e Ethernet
  2c. fechar.py pre  ligações curtas do LAN8742A e RMII até ao MCU, antes que o resto lhes feche as saídas
  2d. fechar.py leque  via de saída para cada pino de sinal do MCU (LQFP-144 em B.Cu)
  3. planos.py     vias de ligação aos planos (GND, +3V3 e massas isoladas), bloqueadas
  4. ses.py        exporta o DSN, corre o Freerouting em modo de lote e lê o SES
  5. potencia.py   zonas de cobre do andar de potência em F.Cu
  5b. fechar.py    A* para as ligações que o Freerouting deixou por fazer
  6. serigrafia.py referências e nomes dos conectores nas duas faces
  7. auditoria.py  medidas contra os critérios da auditoria

O Freerouting (https://github.com/freerouting/freerouting, versão 1.9.0) não está no
repositório: indicar o .jar em FREEROUTING (por omissão /opt/fr/freerouting-1.9.0.jar).
Sem ecrã, corre dentro do xvfb-run. A versão 1.9 tenta ver se há versão nova na rede;
sem rede só escreve um erro no registo e continua.
"""
import os
import shutil
import subprocess
import sys
import tempfile

AQUI = os.path.dirname(os.path.abspath(__file__))
JAR = os.environ.get('FREEROUTING', '/opt/fr/freerouting-1.9.0.jar')
PY = os.environ.get('KICAD_PYTHON', sys.executable)


# a ordem de iteração dos conjuntos de texto do Python muda de execução para execução; com
# a semente fixa a disposição automática e as tentativas do portas.py repetem-se
os.environ.setdefault('PYTHONHASHSEED', '0')


def correr(*args, **kw):
    print('>', ' '.join(args), flush=True)
    subprocess.run(args, check=True, cwd=AQUI, **kw)


def main():
    passagens = sys.argv[1] if len(sys.argv) > 1 else '12'
    for s in ('pcb.py', 'pilha.py', 'portas.py'):
        correr(PY, s)
    correr(PY, 'fechar.py', 'pre')
    correr(PY, 'planos.py')                 # as vias de alimentação primeiro, depois as de sinal
    correr(PY, 'fechar.py', 'leque')
    d = tempfile.mkdtemp(prefix='freerouting-')
    dsn, ses = os.path.join(d, 'placa.dsn'), os.path.join(d, 'placa.ses')
    subprocess.run([PY, 'ses.py', 'exportar', dsn], cwd=AQUI)       # o pcbnew pode acabar com segfault à saída
    if not os.path.exists(dsn):
        sys.exit('não foi escrito o DSN')
    xvfb = ['xvfb-run', '-a'] if shutil.which('xvfb-run') and not os.environ.get('DISPLAY') else []
    # -inc PLANO: as redes de plano (GND, +3V3, massas isoladas) não se encaminham, ligam por vias
    correr(*xvfb, 'java', '-jar', JAR, '-de', dsn, '-do', ses, '-mp', passagens, '-mt', '1', '-inc', 'PLANO', '-da')
    if not os.path.exists(ses):
        sys.exit('o Freerouting não escreveu o SES')
    subprocess.run([PY, 'ses.py', 'importar', ses], cwd=AQUI, check=False)
    for s in ('potencia.py', 'fechar.py', 'serigrafia.py', 'auditoria.py'):
        subprocess.run([PY, s], cwd=AQUI, check=False)


if __name__ == '__main__':
    main()
