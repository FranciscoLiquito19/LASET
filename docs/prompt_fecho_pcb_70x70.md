# Prompt — fechar a PCB 70 × 70 mm (Passos 4, 5 e 6)

Copiar tudo abaixo da linha para um chat novo do Claude Code aberto em `C:\Users\Francisco Liquito\Desktop\LASET`.

---

Estás a continuar o projeto LASET (gateway industrial com STM32, Ethernet, CAN FD, RS485/RS232, I2C, GPS e PWM isolado), no branch `pcb-70x70`. A placa de 70 × 70 mm e 4 camadas é gerada **inteiramente por scripts Python** em `hardware/gerador/`, que correm com o Python do KiCad 10. Não edites o `.kicad_pcb` à mão: qualquer correção é feita nos scripts e o pipeline volta a correr de raiz.

O objetivo é **acabar o trabalho de vez**: placa com 0 ligações em falta e DRC limpo (Passo 4), correções de componentes (Passo 5) e documentação, relatório e testes (Passo 6), com um commit por passo.

## Ler primeiro

1. `docs/passagem_pedro_pcb_70x70.md`: guia completo de passagem, com o diagnóstico e o detalhe técnico dos Passos 4 a 6. É a fonte principal.
2. `docs/auditoria_pcb.md` e `docs/prompt_pcb_70x70.md`: critérios originais.
3. `hardware/gerador/auditoria.py`: mede os 13 critérios da secção 10. É o juiz final.
4. `git log --oneline -8` e `git status`.

## Estado exato em que ficou

- **Fechado e no GitHub:** Passos 1, 2 e 3. O último commit (`0273518`, WIP do Passo 4) tinha **64 ligações em falta** e **10/13 critérios OK**. Os 3 que falhavam eram: DRC críticos (1 `via_dangling`), `unconnected_items` e "sinais sem referência" (`/RS485 e RS232/C1N`, com 2,95 mm sem plano de referência).
- **Alterações por commitar** (feitas noutra sessão, seguem as secções 4.1 a 4.3 do guia):
  - `criticos.py`: ligações bloqueadas de XO → C47.1; rede GNDISO_485 completa pela borda (C83.2 → FB6.1 → C82.2, mais U7.11 e U7.14); VISO_485; vias GND e +3V3 no espaço entre U3 e Y2; fugas de U3.39 e U3.31; ligação U1.20 → ilha +5V norte e ilha norte → ilha sul em In2; patilhas MP dos conectores; barreiras para o NRST.
  - `finalizar.py`: removido o bloqueio das bordas das ilhas +5V em In2_Cu (a referência de In2 é In1 = GND sólido); C1N/C1P/C2N/C2P proibidos em In2; `_ciclo_ripup` substituído por um *micro-ripup transacional* (no máximo 2 a 4 redes vítimas, snapshot e rollback se as ligações em falta não descerem, tabu e swaps limitados); pré-fanout com `max_r=1.65`; mais nós e margem nas Rondas 1 e 2.
  - `router.py`: `_astar_core` reescrito com arrays planos e `bytes` (5 a 10× mais rápido); `out_objs` em `add_track`, `add_via` e `route`; `snapshot_items`, `restore_items` e `delete_objs`; `_has_self_ref_conflict` (um sinal não pode cortar a própria referência em In2 por baixo do seu troço em B.Cu); `route_ripup` com `max_nets`, `max_items`, `ripup_pen` e `return_info`.
  - `.vscode/settings.json` (alteração local, **não** entra em commits).
- **Placa no disco:** foi gerada de raiz até ao `criticos.py` (`pcb.py`, `pilha.py`, `potencia.py` e `criticos.py` correram sem erros; só ficou a nota "C20.1->C113.1 ficará para finalizar.py"). **A nova versão do `finalizar.py` nunca chegou a correr**, por isso o efeito das alterações acima ainda não foi medido.

## Como correr (Windows, Git Bash)

```bash
export PYTHONUNBUFFERED=1
PY="/c/Program Files/KiCad/10.0/bin/python.exe"
for s in pcb pilha potencia criticos finalizar serigrafia auditoria; do
  echo "=== $s"; "$PY" hardware/gerador/$s.py || break
done
```

O `finalizar.py` demora vários minutos: corre-o em segundo plano e guarda o log num ficheiro. Para iterar, não é preciso voltar a correr os primeiros scripts se só mexeres no `finalizar.py`: basta guardar uma cópia da placa logo a seguir ao `criticos.py` e repô-la antes de cada tentativa. **O resultado final tem de vir de uma execução completa de raiz.**

## Regras

- **KiCad 10:** nunca chamar `GetWidth()` sem camada sobre `PCB_VIA` (dá assert no Windows). Usar `t.Type() == pcbnew.PCB_VIA_T` e `t.GetWidth(pcbnew.F_Cu)`. Antes de cada commit, confirmar com `git grep -n "GetWidth()" -- "hardware/gerador/*.py"` que nenhuma ocorrência é sobre vias.
- **Não enfraquecer o juiz:** não alterar limiares nem a lógica do `auditoria.py` para um critério passar. Também não desbloquear nem apagar pistas `locked` do `potencia.py` ou do `criticos.py` (HO/LO, Ethernet, REF_CLK, CAN, RS485) para abrir caminho; se for mesmo preciso mexer num sinal crítico, faz-se no `criticos.py` e confirma-se que o critério dele continua OK.
- **Determinismo:** nada de iterar sobre `set()` sem `sorted()`, nada de aleatoriedade sem semente. Duas execuções seguidas têm de dar a mesma placa.
- **Diagnosticar antes de afinar:** se um par continuar em falta, verifica se é alcançável (flood-fill ou BFS sobre a grelha só com o que está bloqueado, como no guia) antes de mexer em parâmetros. Se não for alcançável, o problema está na colocação ou no `criticos.py`, não no router.
- **Commits:** um por passo, só com os ficheiros desse passo. Nunca incluir `.vscode/settings.json`, `KiCad/` nem ficheiros `~*.lck`. Mensagens em português, no estilo dos commits anteriores, e sem linhas de atribuição a IA:
  `git -c user.name="Francisco Liquito" -c user.email="francisco.liqui@gmail.com" commit -m "..."`
  Fazer push (`git push`) só no fim, depois de mostrar o resultado.
- Escrever em português de Portugal, de forma simples.

## Passo 4 — 0 ligações em falta e DRC limpo

1. Correr `finalizar.py`, `serigrafia.py` e `auditoria.py` sobre a placa atual e registar: ligações em falta por rede, DRC por tipo e os 13 critérios.
2. Se houver regressões (erros, critérios que estavam OK e falham, mais de 64 em falta), corrigir primeiro. As alterações por commitar não estão testadas; podem ter bugs (por exemplo no rollback, ou ao reconstruir a grelha com `refresh_unlocked(extra_fn=prot_fn)`).
3. Fechar os pares que faltam, seguindo as secções 4.1 a 4.3 do guia.
4. Resolver o `C1N` sem referência: encaminhar por F.Cu ou dentro da zona +3V3, para não atravessar uma fenda em In2. O mesmo para qualquer outra rede que apareça neste critério.
5. Execução completa de raiz e critério de aceitação:
   - `auditoria.py` com **13/13 [OK]**;
   - **0** `unconnected_items` e **0** violações DRC críticas; `silk_edge_clearance` também a 0;
   - `kicad-cli pcb drc --schematic-parity --format report hardware/laset_gateway.kicad_pcb` sem erros de paridade;
   - atualizar `hardware/plano_70x70.svg` se for gerado pelo pipeline.
6. Commit: `Passo 4: encaminhamento completo (0 ligações em falta e DRC limpo)`.

## Passo 5 — C7, R10 e J1

O detalhe está na secção "PASSO 5" do guia. Resumo:
- **C7:** só o comentário no cabeçalho de `folha_alimentacao.py` (LM5177, `SNVSBU4F`, VCC: 10 µF efetivos no mínimo; 47 µF 10 V X5R em 1206 dá cerca de 18 µF a 5 V).
- **R10:** passar para `10 mOhm 1 W (R_CS, WSLP1206R0100FEA)`, com o cálculo no cabeçalho (5 A no limite de corrente dá 0,25 W, o que esgota a WSL1206 normal). No `bom.py`, criar a chave `R 1206 shunt`, e atualizar `hardware/bom/precos.csv` e `lcsc.csv`.
- **J1:** pegada `Connector_Molex:Molex_Micro-Fit_3.0_43650-0212_1x02-1MP_P3.00mm_Horizontal` (`MOLEX_2P_SMD` em `comum.py`), atualizando a referência e o preço na BOM. Confirmar no `pcb.py` que as patilhas mais largas não tocam em H1 nem em F1; se tocarem, mover J1 em `ANCORAS`.
- Regenerar e validar: `gerar.py`, `verificar.py`, `bom.py`, `firmware/testes/pinos.py`, `kicad-cli sch erc --severity-error` (só pode restar o erro aceite dos `VCAP`) e o pipeline da PCB de raiz, outra vez com 13/13 e 0 em falta.
- Commit do Passo 5.

## Passo 6 — Documentação, relatório e testes finais

Seguir a secção "PASSO 6" do guia:
- Atualizar `README.md`, `hardware/README.md`, `docs/revisao_final.md` e `template_laset/Capitulos/Projecto.tex` com os valores **medidos** pelo `auditoria.py` (nada inventado; o "antes" vem de `docs/auditoria_pcb.md`). Passar de KiCad 9 para KiCad 10 onde for preciso.
- Exportar `hardware/laset_gateway.pdf` (esquema) e `hardware/laset_gateway_pcb.pdf` (placa; ver como foi feito em `git show 11468f0`).
- Compilar o relatório: `cd template_laset && latexmk -pdf -outdir=build -interaction=nonstopmode -halt-on-error -file-line-error Modelo_LaSET.tex`, sem erros nem referências indefinidas.
- Testes: `verificar.py`, `pinos.py`, `laset_pc.py autoteste`, ERC, DRC e `git grep "GetWidth()"`. Os testes C/C++ e o firmware precisam de `cmake` e `arm-none-eabi-gcc`, que não estão instalados neste Windows: se continuarem indisponíveis, dizê-lo no resumo final em vez de os dar como feitos.
- Commit do Passo 6.

## No fim

Mostrar um resumo curto: a tabela dos 13 critérios com os valores finais, o DRC, a lista de commits criados, o que não foi possível correr e porquê, e os pontos a levar ao docente (secção 6 do guia: RJ45 THT, 2 furos M3 em diagonal, conectores SMD escolhidos). Depois perguntar se faço o `git push`.
