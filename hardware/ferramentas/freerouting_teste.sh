#!/bin/bash
# Teste de encaminhamento com o Freerouting, numa cópia (nunca mexe na placa original).
#
# Uso (Git Bash):
#   bash freerouting_teste.sh <placa.kicad_pcb> <pasta_saida> [passagens]
#     passagens: 30 por omissão. Com 0 só prepara o DSN.
#   Se <pasta_saida>/placa_fr.ses já existir, não volta a encaminhar: só importa e resume.
#
# Precisa do freerouting-cli (v2.6.0, nativo, sem Java):
#   https://github.com/freerouting/freerouting/releases
#   caminho na variável FREEROUTING, ou no sítio por omissão abaixo.
#
# Passos: cópia + .kicad_pro -> DRC com zonas cheias e gravadas -> DSN (pcbnew) ->
#   remendo do DSN (In2 = "power"; cobre existente = "protect") -> Freerouting ->
#   importa o SES numa cópia -> DRC -> ligações por fazer por rede.
#
# Leitura: comparar placas pelo nº de "unrouted" na paragem (estagnação ou limite de
# passagens), com as mesmas passagens. A mesma placa varia ±3. O andar de potência do U1
# e as vias dos planos falham sempre (fazem-se à mão): olhar para os SINAIS que falham.
# Uma corrida demora 25-40 min (as passagens + otimização antes de gravar).
set -e
PLACA="$1"; OUT="$2"; MP="${3:-30}"
[ -f "$PLACA" ] && [ -n "$OUT" ] || { echo "uso: $0 placa.kicad_pcb pasta_saida [passagens]"; exit 1; }
KC="/c/Program Files/KiCad/10.0/bin"
FR="${FREEROUTING:-$HOME/ferramentas_ext/freerouting/cli/freerouting-cli.exe}"
mkdir -p "$OUT/imp"
OUTW=$(cygpath -m "$OUT")

if [ ! -f "$OUT/placa_fr.ses" ]; then
  cp "$PLACA" "$OUT/placa.kicad_pcb"
  cp "${PLACA%.kicad_pcb}.kicad_pro" "$OUT/placa.kicad_pro"
  "$KC/kicad-cli.exe" pcb drc --refill-zones --save-board -o "$OUT/drc.rpt" "$OUT/placa.kicad_pcb" > /dev/null
  "$KC/python.exe" -I - "$OUTW" <<'PY'
import sys, re, pcbnew
d = sys.argv[1]
b = pcbnew.LoadBoard(d + "/placa.kicad_pcb")
print("DSN:", pcbnew.ExportSpecctraDSN(b, d + "/placa.dsn"))
s = open(d + "/placa.dsn", encoding="utf-8").read()
s = re.sub(r"(\(layer PWR\s*\(type )signal\)", r"\1power)", s, count=1)
n = s.count("(type route)")
s = s.replace("(type route)", "(type protect)")
open(d + "/placa_fr.dsn", "w", encoding="utf-8").write(s)
print("In2 power:", bool(re.search(r"\(layer PWR\s*\(type power\)", s)), "| cobre fixo:", n)
PY
  [ "$MP" = "0" ] && { echo "só preparado"; exit 0; }
  [ -x "$FR" ] || { echo "freerouting-cli não encontrado: $FR"; exit 1; }
  echo "Freerouting ($MP passagens), registo em $OUT/fr.log ..."
  ( cd "$OUT" && "$FR" -de placa_fr.dsn -do placa_fr.ses -mp "$MP" -l en > fr.log 2>&1 )
fi

[ -f "$OUT/fr.log" ] && grep -oE "(stagnation|pass limit) with [0-9]+ unrouted" "$OUT/fr.log" | tail -1
cp "$OUT/placa.kicad_pro" "$OUT/imp/placa.kicad_pro"
"$KC/python.exe" -I - "$OUTW" <<'PY'
import sys, pcbnew
d = sys.argv[1]
b = pcbnew.LoadBoard(d + "/placa.kicad_pcb")
print("SES importado:", pcbnew.ImportSpecctraSES(b, d + "/placa_fr.ses"))
pcbnew.SaveBoard(d + "/imp/placa.kicad_pcb", b)
PY
"$KC/kicad-cli.exe" pcb drc --refill-zones --format json -o "$OUT/imp/drc.json" "$OUT/imp/placa.kicad_pcb" > /dev/null
"$KC/python.exe" -I - "$OUTW/imp/drc.json" <<'PY'
import sys, json, re, collections
j = json.load(open(sys.argv[1], encoding="utf-8"))
u = j.get("unconnected_items", [])
c = collections.Counter()
for it in u:
    m = re.search(r"\[([^\]]+)\]", it["items"][0]["description"])
    c[m.group(1) if m else "?"] += 1
print("DRC por ligar:", len(u))
for rede, k in sorted(c.items(), key=lambda x: -x[1]):
    print(f"  {k:3d}  {rede}")
e = collections.Counter(x["type"] for x in j["violations"] if x["severity"] == "error")
print("erros (das pistas do Freerouting, não da placa):", e.most_common())
PY
