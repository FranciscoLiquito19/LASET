# Passagem de contexto: PCB v2 (para continuar noutro PC ou noutro chat)

Última atualização: 13/12/2026. Ramo `feedback-stor-v2`.

## 1. Como trabalhamos

- **O Francisco nunca tinha feito uma PCB.** Guia-o passo a passo, em português de Portugal,
  com etapas pequenas («sem dar passos maiores que a perna»).
- **Pensa sempre nas ligações futuras** antes de pôr cobre. Se uma solução tapa trabalho que vem
  depois, para e diz. Se for melhor voltar atrás e mudar componentes, diz.
- **Se não conseguires fazer uma coisa bem, para.** Ele faz à mão com as coordenadas que lhe deres.
- **Verifica antes de afirmar.** Valida sempre numa cópia (DRC com as zonas cheias) antes de
  gravar na placa.
- **Medir antes de decidir (desde 13/12/2026).** Qualquer mudança de disposição ou de pinos é
  primeiro simulada numa cópia com `auditoria.py` (1–2 min). Se for grande, também com
  `freerouting_teste.sh` (30–40 min). Só se propõe ao Francisco com uma tabela de números.
  Isto acabou com o avança-e-recua dos dias anteriores.
- **Dois chats, dois papéis** (decisão do Francisco, 11/12/2026):
  - **Executor:** faz as etapas por script. Segue `docs/prompt_vias_planos.md`. Mostra sempre a
    proposta (imagem, DRC, auditoria) antes de aplicar.
  - **Avaliador:** verifica cada proposta e cada placa aplicada no próprio ficheiro, não só no
    relatório. Corre as auditorias. Diz ao Francisco o que responder ao executor.
- **Regras fixas:**
  - KiCad **fechado** antes de escrever na placa ou no esquema:
    `Get-Process kicad,pcbnew,eeschema`.
  - Antes de gravar, cópia de segurança em `hardware/_copias/` (fora do git).
  - **Nunca correr `hardware/gerador/`.** Repõe a versão antiga, com o H743.
  - O esquema está **aprovado pelo professor**. Mudar uma pegada é aceitável (o campo está
    escondido e o PDF não muda), mas **não se mudam ligações sem o OK dele**. A troca de pinos
    das PWM (13/12) teve esse OK.
  - No KiCad, nunca usar *Update PCB from Schematic* com «Replace footprints». Repõe as 0603.
    Para passar pegadas para o esquema, usar *Schematic Editor → Tools → Edit Symbol Fields*,
    com «Group symbols» desligado.
  - Commits e push só quando o Francisco pedir, nunca para `master`, com
    `git -c user.name="Francisco Liquito" -c user.email="<email dele>" commit ...`, **sem**
    linhas de coautoria de IA.
  - pcbnew: `board.Delete(item)` (o `Remove` dá segfault). Vias:
    `PCB_VIA.GetWidth(pcbnew.F_Cu)`. O DRC numa cópia precisa do `.kicad_pro` ao lado.
  - O firmware fica para depois (port para o H563). Stocks e preços ficam para o fim.

## 2. Ferramentas (em `hardware/ferramentas/`, com o Python do KiCad)

Python: `"C:\Program Files\KiCad\10.0\bin\python.exe"` (KiCad 10.0.8). Correr dentro de
`hardware/ferramentas/`.

| Script | Para quê |
|---|---|
| `drc_resumo.py placa [REDES…]` | DRC com as zonas cheias, numa cópia. Mostra os erros graves e as ligações por fazer por rede. Usar só o fim do nome da rede: `SW1`, não `/Alimentação/SW1`. |
| **`auditoria.py placa [prefixo]`** | **Auditoria global de encaminhamento** (45–95 s). Encaminha todas as ligações em grelha de 0,3 mm com congestão negociada e diz onde há sobrecarga: `prefixo.txt` (zonas sobrecarregadas, com redes e peças por perto; pinos de plano sem caminho) e `prefixo.png`. Número-chave: **células em conflito** (menos é melhor). `ITER=20` no ambiente dá mais iterações. Ruído ±5–10: só conta uma diferença grande. **Exagera os ganhos**: confirmar com o Freerouting antes de mexer no esquema. |
| **`freerouting_teste.sh placa pasta [passagens]`** | (Git Bash) Freerouting numa cópia: DSN remendado → encaminhamento → importa → DRC → **o que fica por ligar, por rede**. 30–40 min. Precisa do `freerouting-cli` v2.6.0 (ver o cabeçalho do script). Comparar placas pelo nº na paragem e pelos **sinais** que falham (potência e planos falham sempre). |
| `folgas_u3.py placa` | Mede o canal U3/U6 e a coluna U3/U7 (folgas e lugares de via). |
| `variante1_u6.py entrada saida` | Aplica a variante 1 (secção 4). |
| `trocar_pinos_pwm.py` | Já aplicado (troca das PWM no esquema). Fica como registo. |
| `lugares_vias.py antes depois U3 [U4…]` | Diz se uma alteração tirou lugar às vias dos sinais junto aos pinos de um CI. Um pino com via da mesma rede a ≤ 2 mm conta como «já tem via». |
| `verificar_disposicao.py` | Distâncias dos condensadores de desacoplamento e courtyards. |
| `vias_planos.py`, `planos_vias/*.json` | Executor: vias de massa e alimentação por etapas. |
| `fase_a.py`, `colocar_b.py` | Executor: fase A. Em modo `prova`, repõe as vias de prova numa cópia. |
| `rotear.py`, `u1_ligar.py` | Executor: roteador em grelha (A*) para ligações curtas; `u1_ligar.py entrada saida` fecha os pinos 13–19 do U1 (lê o `colocar_b.py`). |
| `estudo_u1.py`, `estudo_u3.py`, `desenho_u3.py` | Estudos do executor (U1 e interior do U3). Só leitura. |
| `pistas.py` | Etapas com coordenadas explícitas (pistas de porta, bloco HB1/SW1/CSA/CSB). |
| `dispor.py` | Tabelas das posições (FIXAS). **Não correr sobre a placa**; só se atualizam as tabelas. |

## 3. Estado da placa (`hardware/laset_gateway.kicad_pcb`)

- 70 × 70 mm, 4 camadas: F.Cu, In1 = GND, In2 = +3V3 com uma região de +5V, B.Cu.
- MCU U3 = STM32H563VIT6 (LQFP100).
- DRC: **0 erros graves, 453 ligações por fazer.** 207 peças, 179 pistas.
- **Feito:**
  - disposição, planos, andar de potência;
  - pistas de porta HO1, HO2, LO1 e LO2, e bloco HB1/SW1/CSA/CSB;
  - etapa 1 das vias: massas dos domínios isolados;
  - fase A: R3–R8 e C4–C6 em 0402 junto ao U1; D3 e R21; R34–R37 e C41 junto ao U4;
    corredor RXD1/RXD0/CRS_DV/MDIO e PG_5V; pares RX e TX até ao J3;
  - **troca de pinos das PWM** (13/12, com OK do professor), no esquema e na placa:

    | Rede | Pino novo | Função |
    |---|---|---|
    | PWM1 | PE6 (5) | TIM15_CH2 |
    | PWM2 | PE5 (4) | TIM15_CH1 |
    | PWM_FALHA | PE3 (2) | TIM15_BKIN (paragem por hardware de PWM1/PWM2) |
    | PWM3 | PB7 (93) | TIM4_CH2 (parado por firmware, de preferência na interrupção do break do TIM15) |
    | CAN1_SILENT | PC12 (80) | |
    | CAN2_SILENT | PB4 (90) | |
    | I2C1_PWR | PA8 (67) | |
    | I2C2_PWR | PA9 (68) | |

    Pinos livres: 3, 40, 42, 44, 46. Antes estavam em TIM1 (PE9/11/13/15), na fila de cima do
    U3, e as PWM tinham de atravessar o U3 até ao U14. Agora saem do canto junto ao U14.
- **Não aplicado:** a opção 2 do U1 (CFG/SLOPE/RT), a fase B e as vias do interior do U3. O
  estudo do executor mostrou que as 11 vias da fila de cima cabem dentro do U3; está em
  `desenho_u3.py`, mas não foi aplicado.

## 4. Auditoria de 13/12/2026 (porque se decidiu o que se decidiu)

**Auditoria** (células em conflito) e **Freerouting** (estratégia normal, mesmo cobre fixo):

| Placa | Auditoria | Freerouting (por ligar) | Sinais que falham no Freerouting |
|---|---|---|---|
| Antes da troca das PWM | 53 | 45 | — |
| Atual | 40 | 38 (3 corridas) | 12: ETH ×4, RS485 ×4, CAN1_RX, RS232_TX, CAN2_SILENT, I2C1_SDA |
| Variante 1 (U6 −2 mm) | 23–27 | 33 (incompleta) | não analisados: a corrida não gravou as pistas |
| Variante 1 + H1 (GPIO na fila de cima) | 8 | 32 | 10: ETH ×5, RS485 ×3, OSC_IN, GPIO4 |

A corrida da variante 1 sozinha foi interrompida na passagem 29 de 30; 33 é o melhor valor até aí.
Fica quase igual à variante 1 + H1 (32), o que aponta para que o ganho venha da variante 1 e não
da troca dos GPIO. Depois de a aplicar, repetir com `freerouting_teste.sh` para ver os sinais.

Variantes rejeitadas: H2 (GPIO junto ao SW1) e H3 (GPIO intercalados com a Ethernet, 33).

**Decisões (Francisco, 13/12/2026):**
1. **Variante 1: aplicar.** Desce o U6, C70, C73–C77, FB4 e FB5 2 mm. Também desloca as pistas
   GND_CAN2 de cima e a área «auto:isolamento 2», baixa o topo de «auto:In1/In2 GND_CAN2» de
   153,8 para 155,8 e estende a região +5V da In2 com (124,9; 146,3)–(140,5; 148,3). Alarga o
   canal U3/U6 (0,85 mm hoje), onde falha o CAN2_SILENT. Só disposição: o esquema não muda.
   Na cópia, o DRC deu 0 erros graves e 453 ligações por fazer.
2. **H1 (mudar os GPIO de pino): não.** Na placa atual nenhum GPIO falha. A diferença no
   Freerouting é de 12 para 10 sinais, dentro do ruído. Não compensa mexer outra vez no esquema.
3. **O difícil vai primeiro e à mão:**
   - o canto da Ethernet do U3: ETH_MDC, ETH_MDIO, ETH_TX_EN, ETH_TXD0, ETH_NRST;
   - a coluna U3/U7: RS485_DE, RS485_TX, RS485_RX.

   Falham em todas as variantes, e não há pinos alternativos: o RMII TXD0 só existe em PB12 e
   PC10, o TXD1 só em PB15, e o USART2 não tem outra opção útil no LQFP100.
4. O andar de potência do U1 (VIN, VCC, SW1–3, HB2, 5V_PRE, RT, LA) e as vias para os planos
   +3V3 e +5V fazem-se à mão ou por script, nunca pelo Freerouting.

**Aviso para o professor (não bloqueia):** o J13 (GPIO) está em B.Cu por baixo do L1. Os GPIO
passam pelo andar de potência para lá chegar. Com a In1 (GND) a blindar e sinais lentos, é
aceitável.

## 5. A seguir

1. **Executor: aplicar a variante 1**, primeiro numa cópia: DRC, auditoria abaixo de 40 e
   imagem U3/U6. Com o OK do avaliador, passar para a placa real. Atualizar a barreira CAN2 e a
   região +5V da In2 em `docs/prompt_vias_planos.md`, lendo os valores da placa.
2. **Executor: plano para os sinais difíceis** (Ethernet e RS485, secção 4, ponto 3), proposto
   antes de aplicar. Depois de cada passo, correr `auditoria.py`; só se avança se os conflitos não
   subirem.
3. Vias do U3 (as 11 vias do interior já estudadas, mais as de alimentação), U1 (FB/COMP/SS,
   CFG/SLOPE/RT), etapas 3–7 do `prompt_vias_planos.md`.
4. Restantes sinais: Freerouting como ajuda (importar o SES só numa cópia e rever) ou à mão.
5. Ligações Kelvin do R10, resto do LM5177. Serigrafia, Gerbers, stocks e preços (mudar os
   códigos LCSC das 0402).

**Pendentes de documentação:**
- a tabela de pinos de `hardware/README.md` (linha ~300, ainda diz TIM1) e a secção das PWM
  (~341);
- o README do firmware (TIM15 + TIM4);
- confirmar os pinos no CubeMX.

Também falta o executor medir os comprimentos e as vias dos pares Ethernet, só leitura:
TX 15,59 / 16,63 mm, RX 12,03 / 13,53 mm, RXP com 3 vias e RXN com 1.

## 6. Montar o ambiente noutro PC

1. KiCad 10.0.x (tem o Python com pcbnew, numpy e PIL).
2. Git Bash (para o `freerouting_teste.sh`).
3. Freerouting: descarregar `freerouting-cli` v2.6.0 (Windows, nativo, sem Java) de
   https://github.com/freerouting/freerouting/releases e extrair para
   `%USERPROFILE%\ferramentas_ext\freerouting\cli\`, ou definir `FREEROUTING` com o caminho do
   `.exe`.
4. `git pull` no ramo `feedback-stor-v2`. A pasta `hardware/_copias/` não está no git: faz uma
   cópia de segurança nova antes de gravar.
5. Teste rápido: `python drc_resumo.py ../laset_gateway.kicad_pcb` deve dar 0 erros graves e 453
   ligações por fazer (ou menos, se a variante 1 já estiver aplicada).

## 7. Como começar num chat novo

- **Avaliador:**
  > Lê `docs/passagem_pcb_v2.md` e `docs/prompt_vias_planos.md`. És o avaliador. Corre o
  > `drc_resumo.py` e o `auditoria.py` na placa para ver o estado real. Depois diz-me em que
  > ponto da secção 5 estamos e o que mando ao executor.
- **Executor:**
  > Lê `docs/prompt_vias_planos.md` e as secções 1–5 de `docs/passagem_pcb_v2.md`. És o
  > executor. Faz o ponto 1 da secção 5 (variante 1) numa cópia, com `variante1_u6.py`, e
  > mostra-me o DRC, a auditoria e a imagem U3/U6 antes de passar para a placa real. Não
  > reabras as decisões da secção 4. Sem commits.
