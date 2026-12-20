/* Pinos e periféricos da placa: única tabela de pinos do firmware.
 *
 * PCB LASET v2: STM32H563VIT6 (LQFP-100), esquema hardware/mcu.kicad_sch. Cada sinal tem
 * três #define com o mesmo nome da rede do esquema: <REDE>_PORTA, <REDE>_PINO e, se usar
 * uma função alternativa, <REDE>_AF. O testes/pinos.py confere esta tabela com as redes
 * dos pads do U3 em hardware/laset_gateway.kicad_pcb (corre na CI).
 *
 * NUCLEO-H563ZI: os mesmos pinos, exceto os dois da Ethernet que a placa da ST liga a
 * outros pinos (ETH_TX_EN e ETH_TXD0, bloco PLACA_NUCLEO abaixo) e a consola, que só
 * existe na NUCLEO (USART3 no VCP do ST-LINK). Na NUCLEO o LED é o LD1 verde (PB0). */
#ifndef PLACA_H
#define PLACA_H
#include "stm32h5xx_hal.h"

/* Prioridade das interrupções dos periféricos que usam a API do FreeRTOS:
 * numericamente >= configLIBRARY_MAX_SYSCALL_INTERRUPT_PRIORITY (5). */
#define PRIO_IRQ_PERIFERICOS   6
/* Paragem do PWM (TIM15, BKIN): não usa o FreeRTOS, por isso fica acima do limite (mais
 * urgente que 5) e não é atrasada pelas secções críticas nem pelos outros periféricos. */
#define PRIO_IRQ_PWM_PARAGEM   2

/* ---- Saídas e entradas simples ---- */
#define LED_PORTA          GPIOB      /* D3 verde, ativo a 1 */
#define LED_PINO           GPIO_PIN_0
/* SILENT dos ADM3057E (1 = só escuta, 0 = normal) */
#define CAN1_SILENT_PORTA  GPIOC
#define CAN1_SILENT_PINO   GPIO_PIN_12
#define CAN2_SILENT_PORTA  GPIOB
#define CAN2_SILENT_PINO   GPIO_PIN_4
/* Alimentação dos sensores I2C: Q5/Q6 (AO3401A, canal P) ligam I2C1_3V3 e I2C2_3V3,
 * ativos a 0. R63/R73 (10k a 3V3) mantêm-nos desligados no reset e R65/R66 (10k a GND)
 * descarregam a rede quando desligam. Os pull-ups do barramento (R61/R62, R71/R72) estão
 * na rede comutada: ver i2c_bus.c para a sequência de ligar e desligar. */
#define I2C1_PWR_PORTA     GPIOA
#define I2C1_PWR_PINO      GPIO_PIN_8
#define I2C2_PWR_PORTA     GPIOA
#define I2C2_PWR_PINO      GPIO_PIN_9
/* Power-good das fontes (dreno aberto com pull-up de 10k: 1 = bom) */
#define PG_5V_PORTA        GPIOE      /* nFLT do LM5177 */
#define PG_5V_PINO         GPIO_PIN_10
#define PG_3V3_PORTA       GPIOE      /* PG do TPS62162 */
#define PG_3V3_PINO        GPIO_PIN_12
/* Reset do LAN8742A (ativo a 0, pull-up R32) */
#define ETH_NRST_PORTA     GPIOD
#define ETH_NRST_PINO      GPIO_PIN_7

/* ---- CAN FD ---- */
#define CAN1_RX_PORTA      GPIOD
#define CAN1_RX_PINO       GPIO_PIN_0
#define CAN1_RX_AF         GPIO_AF9_FDCAN1
#define CAN1_TX_PORTA      GPIOD
#define CAN1_TX_PINO       GPIO_PIN_1
#define CAN1_TX_AF         GPIO_AF9_FDCAN1
#define CAN2_RX_PORTA      GPIOB
#define CAN2_RX_PINO       GPIO_PIN_5
#define CAN2_RX_AF         GPIO_AF9_FDCAN2
#define CAN2_TX_PORTA      GPIOB
#define CAN2_TX_PINO       GPIO_PIN_6
#define CAN2_TX_AF         GPIO_AF9_FDCAN2

/* ---- Série ---- */
/* RS232 (MAX3227E): USART6 */
#define RS232_TX_PORTA     GPIOC
#define RS232_TX_PINO      GPIO_PIN_6
#define RS232_TX_AF        GPIO_AF7_USART6
#define RS232_RX_PORTA     GPIOC
#define RS232_RX_PINO      GPIO_PIN_7
#define RS232_RX_AF        GPIO_AF7_USART6
/* RS485 (ADM2582E): USART2, DE comandado pelo periférico (pull-down R95) */
#define RS485_TX_PORTA     GPIOD
#define RS485_TX_PINO      GPIO_PIN_5
#define RS485_TX_AF        GPIO_AF7_USART2
#define RS485_RX_PORTA     GPIOD
#define RS485_RX_PINO      GPIO_PIN_6
#define RS485_RX_AF        GPIO_AF7_USART2
#define RS485_DE_PORTA     GPIOD
#define RS485_DE_PINO      GPIO_PIN_4
#define RS485_DE_AF        GPIO_AF7_USART2
/* GPS: UART7 (GPS_RX é a entrada do MCU, vinda do TX do recetor) */
#define GPS_RX_PORTA       GPIOE
#define GPS_RX_PINO        GPIO_PIN_7
#define GPS_RX_AF          GPIO_AF7_UART7
#define GPS_TX_PORTA       GPIOE
#define GPS_TX_PINO        GPIO_PIN_8
#define GPS_TX_AF          GPIO_AF7_UART7

/* ---- I2C ---- */
#define I2C1_SCL_PORTA     GPIOB
#define I2C1_SCL_PINO      GPIO_PIN_8
#define I2C1_SCL_AF        GPIO_AF4_I2C1
#define I2C1_SDA_PORTA     GPIOB
#define I2C1_SDA_PINO      GPIO_PIN_9
#define I2C1_SDA_AF        GPIO_AF4_I2C1
#define I2C2_SCL_PORTA     GPIOB
#define I2C2_SCL_PINO      GPIO_PIN_10
#define I2C2_SCL_AF        GPIO_AF4_I2C2
#define I2C2_SDA_PORTA     GPIOB
#define I2C2_SDA_PINO      GPIO_PIN_12
#define I2C2_SDA_AF        GPIO_AF4_I2C2

/* ---- PWM (ADuM6401) e sincronização ---- */
/* PWM1 e PWM2 no TIM15, com paragem por hardware (BKIN) na entrada de falha. O PWM3 fica
 * no TIM4, que não tem BKIN: é parado por firmware na interrupção de paragem do TIM15
 * (pwm.c). Pull-downs de 10k (R91-R93) mantêm as saídas a 0 até o firmware arrancar. */
#define PWM1_PORTA         GPIOE
#define PWM1_PINO          GPIO_PIN_6
#define PWM1_AF            GPIO_AF4_TIM15     /* TIM15_CH2 */
#define PWM2_PORTA         GPIOE
#define PWM2_PINO          GPIO_PIN_5
#define PWM2_AF            GPIO_AF4_TIM15     /* TIM15_CH1 */
#define PWM3_PORTA         GPIOB
#define PWM3_PINO          GPIO_PIN_7
#define PWM3_AF            GPIO_AF2_TIM4      /* TIM4_CH2 */
#define PWM_FALHA_PORTA    GPIOE              /* ativa a 0 */
#define PWM_FALHA_PINO     GPIO_PIN_3
#define PWM_FALHA_AF       GPIO_AF4_TIM15     /* TIM15_BKIN */
#define PWM1_CANAL         TIM_CHANNEL_2
#define PWM2_CANAL         TIM_CHANNEL_1
#define PWM3_CANAL         TIM_CHANNEL_2
#define GPS_PPS_PORTA      GPIOA
#define GPS_PPS_PINO       GPIO_PIN_0
#define GPS_PPS_AF         GPIO_AF1_TIM2      /* TIM2_CH1, 32 bits */

/* ---- Ethernet (RMII, REF_CLK de 50 MHz vindo do REFCLKO do LAN8742A) ---- */
#define ETH_REF_CLK_PORTA  GPIOA
#define ETH_REF_CLK_PINO   GPIO_PIN_1
#define ETH_REF_CLK_AF     GPIO_AF11_ETH
#define ETH_MDIO_PORTA     GPIOA
#define ETH_MDIO_PINO      GPIO_PIN_2
#define ETH_MDIO_AF        GPIO_AF11_ETH
#define ETH_CRS_DV_PORTA   GPIOA
#define ETH_CRS_DV_PINO    GPIO_PIN_7
#define ETH_CRS_DV_AF      GPIO_AF11_ETH
#define ETH_MDC_PORTA      GPIOC
#define ETH_MDC_PINO       GPIO_PIN_1
#define ETH_MDC_AF         GPIO_AF11_ETH
#define ETH_RXD0_PORTA     GPIOC
#define ETH_RXD0_PINO      GPIO_PIN_4
#define ETH_RXD0_AF        GPIO_AF11_ETH
#define ETH_RXD1_PORTA     GPIOC
#define ETH_RXD1_PINO      GPIO_PIN_5
#define ETH_RXD1_AF        GPIO_AF11_ETH
#define ETH_TXD1_PORTA     GPIOB
#define ETH_TXD1_PINO      GPIO_PIN_15
#define ETH_TXD1_AF        GPIO_AF11_ETH
#if defined(PLACA_NUCLEO)
/* NUCLEO-H563ZI (UM3115): TX_EN e TXD0 em PG11 e PG13 */
#define ETH_TX_EN_PORTA    GPIOG
#define ETH_TX_EN_PINO     GPIO_PIN_11
#define ETH_TX_EN_AF       GPIO_AF11_ETH
#define ETH_TXD0_PORTA     GPIOG
#define ETH_TXD0_PINO      GPIO_PIN_13
#define ETH_TXD0_AF        GPIO_AF11_ETH
/* Consola: USART3 no VCP do ST-LINK, 115200 baud */
#define CONSOLA_TX_PORTA   GPIOD
#define CONSOLA_TX_PINO    GPIO_PIN_8
#define CONSOLA_TX_AF      GPIO_AF7_USART3
#define CONSOLA_RX_PORTA   GPIOD
#define CONSOLA_RX_PINO    GPIO_PIN_9
#define CONSOLA_RX_AF      GPIO_AF7_USART3
#else
#define ETH_TX_EN_PORTA    GPIOA
#define ETH_TX_EN_PINO     GPIO_PIN_5
#define ETH_TX_EN_AF       GPIO_AF11_ETH
#define ETH_TXD0_PORTA     GPIOC
#define ETH_TXD0_PINO      GPIO_PIN_10
#define ETH_TXD0_AF        GPIO_AF11_ETH
#endif

/* Endereço do LAN8742A no MDIO (PHYAD0 = 0, na PCB e na NUCLEO) */
#define ETH_PHY_ENDERECO   0

/* Pegas dos periféricos, com o nome da função e não da instância */
extern FDCAN_HandleTypeDef hfdcan1, hfdcan2;
extern TIM_HandleTypeDef   htim_pwm12;   /* TIM15: PWM1, PWM2 e BKIN */
extern TIM_HandleTypeDef   htim_pwm3;    /* TIM4: PWM3 */
extern TIM_HandleTypeDef   htim_pps;     /* TIM2: captura do PPS */
extern UART_HandleTypeDef  huart_rs232, huart_rs485, huart_gps;
#if defined(PLACA_NUCLEO)
extern UART_HandleTypeDef  huart_consola;
#endif
extern I2C_HandleTypeDef   hi2c1, hi2c2;
extern ETH_HandleTypeDef   heth;
extern IWDG_HandleTypeDef  hiwdg;

void sistema_relogios(void);
void sistema_memoria(void);          /* MPU e ICACHE */
void perifericos_iniciar(void);
void i2c_bus_iniciar(void);          /* i2c_bus.c: configura os dois I2C e liga os sensores */
void can_configurar(uint32_t modo);  /* FDCAN_MODE_NORMAL, _INTERNAL_LOOPBACK, ... */
/* Configura um pino na função alternativa (stm32h5xx_hal_msp.c) */
void pino_af(GPIO_TypeDef *porta, uint32_t pino, uint32_t af, uint32_t modo, uint32_t pull);
void Error_Handler(void);

#endif
