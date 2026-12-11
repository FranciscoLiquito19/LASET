# Simulação: alimentação comutada dos sensores I2C (Falstad)

Feedback do docente (10/12/2026): com o Q5 (AO3401A) desligado, o dreno (`I2C1_3V3`)
ficava a flutuar. Acrescentaram-se R65 e R66 (10k a GND). Esta simulação mostra a
diferença.

## Abrir

- `python3 -I gerar_falstad.py` escreve `i2c_alimentacao.txt` e imprime o URL direto
  (falstad.com/circuit, parâmetro `cct`).
- Ou no [Falstad](https://www.falstad.com/circuit/circuitjs.html): *File > Open File*
  e escolher `i2c_alimentacao.txt`.
- Para ver as formas de onda: clicar com o botão direito na rede `I2C1_3V3` de cada
  circuito (ou no C93) e escolher *View in New Scope*.

## Circuito

Dois blocos iguais, comandados pelo mesmo PE5 (onda quadrada de 5 Hz, 0 / 3,3 V: 100 ms
ligado, 100 ms desligado):

| Elemento | Valor | Papel |
|---|---|---|
| Q5 | canal P, Vth 0,9 V | interruptor do lado alto (AO3401A) |
| R63 | 10k a 3V3 | porta a 1 no reset: sensor desligado até o firmware decidir |
| R64 | 1k | entre o PE5 e a porta (Vgs ligado = -3,0 V; 0,3 mA no pino) |
| C92 + C93 | 100 nF + 1 µF | desacoplamento do sensor |
| R65 | 10k a GND | **só no bloco da direita** |
| R62 | 2,2k | pull-up do SDA, na rede comutada |
| `sensor` | 1k (interruptor) | carga do sensor ligado |
| `SDA a 0` | interruptor | firmware a pôr SDA a 0 com o sensor desligado |

Nota: o MOSFET do Falstad não tem fuga quando está cortado. Na placa, a fuga do AO3401A
(I_DSS até 1 µA) e a do sensor decidem a tensão a que a rede fica sem R65; pode ser
qualquer valor entre 0 e 3,3 V, e o sensor pode ficar meio alimentado.

## Resultados esperados (contas; confirmar nos gráficos do Falstad)

| Caso, Q5 desligado | Descarga da `I2C1_3V3` |
|---|---|
| Sem R65, sem sensor, SDA solto | não desce: fica a 3,3 V (tensão indefinida na placa) |
| Com R65 | τ = 10k × 1,1 µF = 11 ms; < 0,3 V em 26 ms, < 0,1 V em 38 ms |
| Com R65 e SDA/SCL a 0 (firmware) | τ ≈ 1,1 ms; < 0,1 V em 4 ms |
| Com R65 e sensor de 1k | τ ≈ 1,0 ms |
| Com R65 e fuga de 1 µA do Q5 | fica a 10 mV |

Ao ligar, o Q5 carrega os 1,1 µF a partir do +3V3 (64 µF nominais): queda de ~56 mV, sem
risco para o MCU.

## Consequência para o firmware

Os pull-ups (R61/R62, R71/R72) estão na rede comutada. Com o sensor desligado essa rede está
a 0 V, por isso o MCU **não pode pôr SCL/SDA a 1**: alimentaria o sensor pelos díodos de
proteção (dele e do PRTR5V0U2X). O firmware (`firmware/Core/Src/i2c_bus.c`) faz:

- **desligar:** para o I2C, põe SCL e depois SDA a 0 em dreno aberto (sem gerar START/STOP)
  e só então corta o Q5. As linhas ficam a 0 V e ajudam a descarregar a rede;
- **ligar:** SCL/SDA em alta impedância, liga o Q5, espera 20 ms, liberta o barramento se
  algum escravo segurar o SDA (9 impulsos e STOP) e inicia o I2C.

Comando do PC: `laset_pc.py ... i2c-alim --canal 0 desligar` (ou `ligar`; sem argumento
lê o estado). Com o sensor desligado, leituras e escritas I2C respondem ERRO.
