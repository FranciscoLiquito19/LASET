# Passagem de contexto: PCB v2 (para continuar noutro PC ou noutro chat)

Última atualização: 12/12/2026. Ramo `feedback-stor-v2`, último commit da placa `6688b81`.

## 1. Como trabalhamos

- **O Francisco nunca tinha feito uma PCB.** Guia-o passo a passo, em português de Portugal,
  com etapas pequenas («sem dar passos maiores que a perna»).
- **Pensa sempre nas ligações futuras** antes de pôr cobre. Se uma solução tapa trabalho que vem
  depois, para e diz. Se for melhor voltar atrás e mudar componentes, diz.
- **Se não conseguires fazer uma coisa bem, para.** Ele faz à mão com as coordenadas que lhe deres.
- **Verifica antes de afirmar.** Valida sempre numa cópia (DRC com as zonas cheias) antes de
  gravar na placa.
- **Dois chats, dois papéis** (decisão do Francisco, 11/12/2026):
  - **Executor:** faz as etapas das vias e da disposição por script. Segue
    `docs/prompt_vias_planos.md`. Mostra sempre a proposta (imagem, DRC, verificações) antes de
    aplicar.
  - **Avaliador:** verifica cada proposta e cada placa aplicada no próprio ficheiro, não só no
    relatório. Diz ao Francisco o que responder ao executor.
- **Regras fixas:**
  - KiCad **fechado** antes de escrever na placa: `Get-Process kicad,pcbnew,eeschema`.
  - Antes de gravar, cópia de segurança em `hardware/_copias/` (fora do git).
  - **Nunca correr `hardware/gerador/`.** Repõe a versão antiga, com o H743.
  - O esquema está **aprovado pelo professor**. Mudar uma pegada é aceitável (o campo está
    escondido e o PDF não muda), mas **não se mudam ligações**.
  - No KiCad, nunca usar *Update PCB from Schematic* com «Replace footprints». Repõe as 0603.
    Para passar pegadas para o esquema, usar *Schematic Editor → Tools → Edit Symbol Fields*,
    com «Group symbols» desligado.
  - Commits e push só quando o Francisco pedir, nunca para `master`, com
    `git -c user.name="Francisco Liquito" -c user.email="<email dele>" commit ...`, **sem**
    linhas de coautoria de IA.
  - pcbnew: `board.Delete(item)` (o `Remove` dá segfault). Vias:
    `PCB_VIA.GetWidth(pcbnew.F_Cu)`. O DRC numa cópia precisa do `.kicad_pro` ao lado.
  - O firmware fica para depois (port para o H563). Stocks e preços ficam para o fim.

## 2. Ferramentas (em `hardware/ferramentas/`, todas com o Python do KiCad)

Python: `"C:\Program Files\KiCad\10.0\bin\python.exe"` (KiCad 10.0.8).

| Script | Para quê |
|---|---|
| `drc_resumo.py placa [REDES…]` | DRC com as zonas cheias, numa cópia. Mostra os erros graves e as ligações por fazer por rede. Usar só o fim do nome da rede: `SW1`, não `/Alimentação/SW1`. |
| `lugares_vias.py antes depois U3 [U4…]` | Diz se uma alteração tirou lugar às vias dos sinais junto aos pinos de um CI. Dá falsos avisos quando uma peça sai da área à volta do CI. |
| `verificar_disposicao.py` | Distâncias dos condensadores de desacoplamento e courtyards. |
| `vias_planos.py`, `planos_vias/*.json` | Executor: vias de massa e alimentação por etapas. |
| `fase_a.py`, `colocar_b.py` | Executor: fase A. Em modo `prova`, repõe as vias de prova numa cópia. |
| `rotear.py`, `u1_ligar.py` | Executor: roteador em grelha (A*) para ligações curtas; `u1_ligar.py entrada saida` fecha os pinos 13–19 do U1 (correr dentro de `hardware/ferramentas/`, porque lê o `colocar_b.py`). |
| `pistas.py` | Etapas com coordenadas explícitas (pistas de porta, bloco HB1/SW1/CSA/CSB). |
| `dispor.py` | Tabelas das posições (FIXAS). **Não correr sobre a placa**; só se atualizam as tabelas. |

## 3. Estado da placa (`hardware/laset_gateway.kicad_pcb`)

- 70 × 70 mm, 4 camadas: F.Cu, In1 = GND, In2 = +3V3 com uma região de +5V, B.Cu.
- DRC: **0 erros graves, 453 ligações por fazer.**
- **Feito:**
  - disposição, planos, andar de potência;
  - pistas de porta HO1, HO2, LO1 e LO2, e bloco HB1/SW1/CSA/CSB;
  - etapa 1 das vias: massas dos domínios isolados;
  - **fase A:**
    - R3–R8 e C4–C6 em 0402 junto aos pinos 13–19 do U1 (também no esquema);
    - D3 e R21 na borda de baixo;
    - R34–R37 à direita do U4, C41 junto ao U4.9;
    - corredor em cima RXD1/RXD0/CRS_DV/MDIO e PG_5V;
    - pares RX e TX até ao J3, com o RX a cruzar com 2 vias (o J3 **não** foi trocado no esquema).
- **Porque estamos nisto:** a etapa 2 (vias do MCU) falhou, porque 6 dos 7 pinos de alimentação
  do U3 ficavam sem via. A causa é a disposição inicial, demasiado cheia por baixo do U3. A fase A
  e a fase B libertam esse espaço.

## 4. Onde ficou (decisão pendente)

O executor tentou fechar as ligações curtas do LM5177. O CFG, o SLOPE e o RT cabem. O FB, o
COMP e o SS só cabem todos se o **C80** (10 µF do U7, em baixo, 138,0–142,7 × 123,9–126,3)
sair dali. A via do +5V do R7 pode ser a via de +5V que já existe em (140,5; 123,3), à saída do
R13.

**Recomendação do avaliador: a opção 2 do executor.** Aplicar já o CFG, o SLOPE e o RT (com as
vias de GND), e fazer o FB, o COMP e o SS dentro da fase B, **pondo-os em primeiro lugar**. O C80,
o C22 e o C33 adaptam-se a eles, e não o contrário. O C80 continua junto ao pino de alimentação
do U7.

## 5. A seguir

1. **Fase B:** deixar livre, em baixo, uma faixa de ~1,8 mm para dentro das pontas dos pinos do
   U3; o desacoplamento logo a seguir; os cristais Y1 e Y3 fora de baixo da fila de pinos.
   Também:
   - FB/COMP/SS do U1 primeiro;
   - reservar o caminho de baixo do TX_EN entre as vias (138,0; 128,55) e (148,25; 125,8);
   - R33 junto à pista do MDIO;
   - R9 do PG_5V.
2. Voltar a correr a etapa 2, que tem de ligar **os 7 pinos de alimentação do U3**. Se a fase B
   não chegar, parar e pensar numa reorganização maior da zona do MCU, sem continuar a remendar.
3. Etapas 3–7 do `prompt_vias_planos.md`.
4. Ligações Kelvin do R10, resto do LM5177 (VIN, VCC, HB2, SW2, EN).
5. Sinais à mão (Francisco), serigrafia, Gerbers, stocks e preços (mudar os códigos LCSC das 0402).

## 6. Como começar num chat novo

- **Avaliador:** «Lê `docs/passagem_pcb_v2.md` e `docs/prompt_vias_planos.md`. És o avaliador.
  Começa por correr o `drc_resumo.py` na placa para ver o estado real.»
- **Executor:** «Lê `docs/prompt_vias_planos.md` e a secção 4 e 5 de `docs/passagem_pcb_v2.md`.
  És o executor. Segue com a opção 2 e depois a fase B; mostra antes de aplicar.»

  Depois, a primeira tarefa (resposta pendente ao executor, ainda não enviada a 12/12/2026):

  > Opção 2, com uma condição: na fase B, o FB, o COMP e o SS são colocados primeiro, e o C80,
  > o C22 e o C33 adaptam-se a eles. O C80 continua junto ao pino de alimentação do U7. O +5V
  > do R7 pode ligar à via de +5V em (140,5; 123,3): aceito.
  > Aplica agora o CFG, o SLOPE e o RT, com as vias de GND (cópia de segurança, KiCad fechado)
  > e mostra-me o drc_resumo.py com essas 3 redes a 0. Depois prepara a fase B e mostra-a
  > antes de aplicar.
