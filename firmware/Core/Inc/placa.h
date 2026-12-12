/* Pinos e periféricos, iguais ao esquema (hardware/gerador/folha_mcu.py).
 * A NUCLEO-H753ZI e a PCB usam os mesmos pinos; só mudam o relógio (8 MHz do ST-LINK
 * em bypass / cristal de 25 MHz) e a consola, que só existe na NUCLEO (USART3/VCP). */
#ifndef PLACA_H
#define PLACA_H
#include "stm32h7xx_hal.h"

#define PRIO_IRQ_PERIFERICOS   6   /* >= configLIBRARY_MAX_SYSCALL_INTERRUPT_PRIORITY */

/* LED de estado (na NUCLEO é o LD1 verde) */
#define LED_PORTA   GPIOB
#define LED_PINO    GPIO_PIN_0
/* SILENT dos transceivers CAN FD (alto = só escuta) */
#define CAN1_SILENT_PORTA GPIOG
#define CAN1_SILENT_PINO  GPIO_PIN_2
#define CAN2_SILENT_PORTA GPIOG
#define CAN2_SILENT_PINO  GPIO_PIN_3
/* Alimentação dos sensores I2C (esquema v2): Q5/Q6 (AO3401A, canal P) ligam I2C1_3V3 e
 * I2C2_3V3, ativos a 0. R63/R73 (10k a 3V3) mantêm-nos desligados no reset e R65/R66 (10k
 * a GND) descarregam a rede quando desligam. Os pull-ups do barramento (R61/R62, R71/R72)
 * estão na rede comutada: ver i2c_bus.c para a sequência de ligar e desligar. */
#define I2C1_PWR_PORTA GPIOE
#define I2C1_PWR_PINO  GPIO_PIN_5
#define I2C2_PWR_PORTA GPIOE
#define I2C2_PWR_PINO  GPIO_PIN_6
/* SCL/SDA, para os pôr a 0 com o sensor desligado (as funções alternativas estão em
 * stm32h7xx_hal_msp.c). No STM32H563 (LQFP-100) o I2C2_SDA passa para PB12. */
#define I2C1_SCL_PORTA GPIOB
#define I2C1_SCL_PINO  GPIO_PIN_8
#define I2C1_SDA_PORTA GPIOB
#define I2C1_SDA_PINO  GPIO_PIN_9
#define I2C2_SCL_PORTA GPIOB
#define I2C2_SCL_PINO  GPIO_PIN_10
#define I2C2_SDA_PORTA GPIOB
#define I2C2_SDA_PINO  GPIO_PIN_11
/* Entrada de falha do PWM (TIM1_BKIN, ativa a nível baixo); lida também para o rearme */
#define PWM_FALHA_PORTA GPIOE
#define PWM_FALHA_PINO  GPIO_PIN_15
/* Power-good das fontes */
#define PG_PORTA    GPIOF
#define PG_5V_PINO  GPIO_PIN_2
#define PG_3V3_PINO GPIO_PIN_3

extern FDCAN_HandleTypeDef hfdcan1, hfdcan2;
extern TIM_HandleTypeDef   htim1, htim2;
extern UART_HandleTypeDef  huart2, huart3, huart6, huart7;
extern I2C_HandleTypeDef   hi2c1, hi2c2;
extern ETH_HandleTypeDef   heth;

void sistema_relogios(void);
void sistema_cache(void);          /* configura também a MPU (Ethernet) */
void perifericos_iniciar(void);
void i2c_bus_iniciar(void);        /* i2c_bus.c: configura os dois I2C e liga os sensores */
void can_configurar(uint32_t modo);   /* FDCAN_MODE_NORMAL, _INTERNAL_LOOPBACK, ... */
void Error_Handler(void);

#endif
