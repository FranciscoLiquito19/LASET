# Passagem do firmware para o STM32H563 (versão 0.3.0)

A PCB v2 trocou o STM32H743ZIT6 (LQFP-144) pelo STM32H563VIT6 (LQFP-100). Este documento
diz o que mudou no firmware e o que falta confirmar com hardware.

## O que mudou

| Parte | Antes (H743) | Agora (H563) |
|---|---|---|
| Núcleo | Cortex-M7 a 480 MHz, caches de instruções e de dados | Cortex-M33 a 240 MHz, ICACHE (sem cache de dados) |
| Bibliotecas | HAL H7 1.11.5, CMSIS H7 | HAL H5 1.7.0, CMSIS H5 1.7.0 |
| FreeRTOS | porto `ARM_CM4F`, SysTick partilhado com a HAL | porto `ARM_CM33_NTZ` (sem TrustZone); a HAL passa para o TIM6 |
| Relógios | HSE 25 MHz, PLL1 960 MHz | HSE 25 MHz (8 MHz na NUCLEO), PLL1 480 MHz: P = 240 MHz, Q = 80 MHz (FDCAN) |
| Memória | AXI SRAM + SRAM D2 sem cache para a Ethernet (MPU) | 640 KB de SRAM contínua; a MPU só tira a cache aos setores da configuração |
| Configuração na flash | banco 2, setores de 128 KB, escrita de 256 bits | banco 2, setores 0 e 1 de 8 KB, escrita de 128 bits |
| ECC estragado na configuração | falha de barramento | NMI (e falha de barramento, se o acesso também falhar): os dois casos estão tratados |
| FDCAN | RAM de mensagens configurável (8 + 8 elementos) | disposição fixa: 3 elementos na FIFO de receção e 3 na de transmissão; as tramas perdidas contam-se |
| PWM | TIM1 CH1-3 + BKIN | TIM15 CH2 (PWM1), CH1 (PWM2) + BKIN; TIM4 CH2 (PWM3), parado na interrupção de paragem do TIM15 |
| RS232 / RS485 | USART2 / USART6 | **USART6 / USART2** (trocados no esquema v2) |
| Vigilante | IWDG1 por registos | IWDG pela HAL |
| Pilhas | só a verificação do FreeRTOS | também MSPLIM/PSPLIM em hardware |
| Consola | sempre (na PCB ia para pinos soltos) | só na NUCLEO; na PCB não gasta tempo |
| Velocidades série gravadas | aceitava de 1200 baud para cima; um valor que o UART recusa parava o arranque | 9600 a 10 Mbit/s; se o UART recusar a gravada, arranca com a de fábrica |
| Vigilante no arranque | só depois de o escalonador arrancar | ligado antes de iniciar os periféricos |
| Verificação dos pinos | contra `hardware/gerador/folha_mcu.py` (H743) | contra os pads do U3 em `laset_gateway.kicad_pcb` e a tabela de funções da ST |

## Pinos (PCB v2)

| Função | Pinos | Periférico |
|---|---|---|
| CAN FD 1 | PD0 RX, PD1 TX, PC12 SILENT | FDCAN1 (AF9) |
| CAN FD 2 | PB5 RX, PB6 TX, PB4 SILENT | FDCAN2 (AF9) |
| RS232 | PC6 TX, PC7 RX | USART6 (AF7) |
| RS485 | PD5 TX, PD6 RX, PD4 DE | USART2 (AF7) |
| GPS | PE7 RX, PE8 TX, PA0 PPS | UART7 (AF7), TIM2_CH1 (AF1) |
| I2C1 | PB8 SCL, PB9 SDA, PA8 alimentação (ativa a 0) | I2C1 (AF4) |
| I2C2 | PB10 SCL, PB12 SDA, PA9 alimentação (ativa a 0) | I2C2 (AF4) |
| PWM | PE6 PWM1, PE5 PWM2, PB7 PWM3, PE3 FALHA | TIM15 (AF4), TIM4 (AF2) |
| Ethernet RMII | PA1 REF_CLK, PA2 MDIO, PA7 CRS_DV, PC1 MDC, PC4 RXD0, PC5 RXD1, PA5 TX_EN, PC10 TXD0, PB15 TXD1, PD7 reset do PHY | ETH (AF11) |
| Outros | PB0 LED, PE10 PG_5V, PE12 PG_3V3 | |

Na NUCLEO-H563ZI, TX_EN e TXD0 da Ethernet estão em PG11 e PG13, e a consola no USART3
(PD8/PD9). Os GPIO1-6 do J13 (PD12-PD15, PC8, PC9) ficam em modo analógico: ainda não
têm uso no firmware.

## A confirmar com hardware

Nada disto correu ainda numa placa. Por ordem, na NUCLEO-H563ZI e depois na PCB:

1. **Arranque e relógio:** o LED pisca a 2 Hz e a consola (só na NUCLEO) mostra
   `SYSCLK 240000000 Hz`.
2. **CAN FD:** o autoteste em loopback (64 bytes, 1/8 Mbit/s) dá `ok` nos dois
   controladores. Com tráfego intenso, ver se aparecem tramas perdidas (FIFO de 3
   elementos); se aparecerem, passar a usar também a FIFO 1.
3. **Ethernet:** ping e `laset_pc.py --udp ... versao`. Na PCB, confirmar com o
   osciloscópio os 50 MHz em PA1 depois do reset do PHY (PD7).
4. **PWM:** 1,5 ms a 50 Hz nos três canais. Pôr a entrada FALHA a 0 e confirmar que as três
   saídas vão a 0 (PWM1 e PWM2 por hardware, PWM3 logo a seguir, na interrupção) e que um
   comando novo as rearma quando a falha passa.
5. **I2C:** a 100 kHz, medir SCL (o valor do TIMINGR foi calculado para 240 MHz, não foi
   gerado pelo CubeMX).
6. **Configuração:** `cfg-gravar`, reiniciar, `cfg-ler`. Depois cortar a alimentação a
   meio de um `cfg-gravar` e confirmar que arranca com a cópia anterior.
7. **Vigilante:** parar o CPU com o depurador e confirmar que não reinicia; sem depurador,
   provocar um ciclo infinito numa tarefa e confirmar o reinício em 4 s.

## Notas para o hardware

- O J2 (SWD) tem 4 pinos e nenhum é 3,3 V. O ST-LINK precisa da tensão da placa no T_VCC:
  ligar ao TP3. Atualizado em `hardware/ARRANQUE.md`.
- O PB4 é NJTRST depois do reset; o firmware passa-o a saída (CAN2_SILENT). Não afeta o SWD.
