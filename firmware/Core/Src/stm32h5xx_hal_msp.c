/* Relógios, pinos (funções alternativas) e interrupções de cada periférico.
 * Os pinos vêm todos de placa.h. */
#include "placa.h"

void pino_af(GPIO_TypeDef *porta, uint32_t pino, uint32_t af, uint32_t modo, uint32_t pull)
{
    GPIO_InitTypeDef g = {0};
    g.Pin = pino;
    g.Mode = modo;
    g.Pull = pull;
    g.Speed = GPIO_SPEED_FREQ_VERY_HIGH;
    g.Alternate = af;
    HAL_GPIO_Init(porta, &g);
}

#define AF_PP(s, pull)  pino_af(s##_PORTA, s##_PINO, s##_AF, GPIO_MODE_AF_PP, (pull))
#define AF_OD(s)        pino_af(s##_PORTA, s##_PINO, s##_AF, GPIO_MODE_AF_OD, GPIO_NOPULL)

static void irq_prio(IRQn_Type n, uint32_t prio)
{
    HAL_NVIC_SetPriority(n, prio, 0);
    HAL_NVIC_EnableIRQ(n);
}

static void irq(IRQn_Type n) { irq_prio(n, PRIO_IRQ_PERIFERICOS); }

void HAL_MspInit(void)
{
    __HAL_RCC_SBS_CLK_ENABLE();
}

void HAL_FDCAN_MspInit(FDCAN_HandleTypeDef *h)
{
    __HAL_RCC_FDCAN_CLK_ENABLE();                 /* relógio comum aos dois controladores */
    if (h->Instance == FDCAN1) {
        AF_PP(CAN1_RX, GPIO_NOPULL);
        AF_PP(CAN1_TX, GPIO_NOPULL);
        irq(FDCAN1_IT0_IRQn);
    } else if (h->Instance == FDCAN2) {
        AF_PP(CAN2_RX, GPIO_NOPULL);
        AF_PP(CAN2_TX, GPIO_NOPULL);
        irq(FDCAN2_IT0_IRQn);
    }
}

void HAL_FDCAN_MspDeInit(FDCAN_HandleTypeDef *h)
{
    /* o relógio fica ligado: o outro controlador pode estar a usá-lo */
    HAL_NVIC_DisableIRQ(h->Instance == FDCAN1 ? FDCAN1_IT0_IRQn : FDCAN2_IT0_IRQn);
}

void HAL_TIM_PWM_MspInit(TIM_HandleTypeDef *h)
{
    if (h->Instance == TIM15) {
        __HAL_RCC_TIM15_CLK_ENABLE();
        AF_PP(PWM1, GPIO_PULLDOWN);
        AF_PP(PWM2, GPIO_PULLDOWN);
        AF_PP(PWM_FALHA, GPIO_PULLUP);
        irq_prio(TIM15_IRQn, PRIO_IRQ_PWM_PARAGEM);   /* paragem (BKIN): pára também o PWM3 */
    } else if (h->Instance == TIM4) {
        __HAL_RCC_TIM4_CLK_ENABLE();
        AF_PP(PWM3, GPIO_PULLDOWN);
    }
}

void HAL_TIM_IC_MspInit(TIM_HandleTypeDef *h)
{
    if (h->Instance == TIM2) {
        __HAL_RCC_TIM2_CLK_ENABLE();
        AF_PP(GPS_PPS, GPIO_PULLDOWN);
        irq(TIM2_IRQn);
    }
}

void HAL_UART_MspInit(UART_HandleTypeDef *h)
{
    if (h->Instance == USART6) {                  /* RS232 */
        __HAL_RCC_USART6_CLK_ENABLE();
        AF_PP(RS232_TX, GPIO_PULLUP);
        AF_PP(RS232_RX, GPIO_PULLUP);
        irq(USART6_IRQn);
    } else if (h->Instance == USART2) {           /* RS485, com DE pelo periférico */
        __HAL_RCC_USART2_CLK_ENABLE();
        AF_PP(RS485_TX, GPIO_PULLUP);
        AF_PP(RS485_RX, GPIO_PULLUP);
        AF_PP(RS485_DE, GPIO_PULLDOWN);
        irq(USART2_IRQn);
    } else if (h->Instance == UART7) {            /* GPS */
        __HAL_RCC_UART7_CLK_ENABLE();
        AF_PP(GPS_TX, GPIO_PULLUP);
        AF_PP(GPS_RX, GPIO_PULLUP);
        irq(UART7_IRQn);
    }
#if defined(PLACA_NUCLEO)
    else if (h->Instance == USART3) {             /* consola (sem interrupções) */
        __HAL_RCC_USART3_CLK_ENABLE();
        AF_PP(CONSOLA_TX, GPIO_PULLUP);
        AF_PP(CONSOLA_RX, GPIO_PULLUP);
    }
#endif
}

void HAL_I2C_MspInit(I2C_HandleTypeDef *h)
{
    if (h->Instance == I2C1) {
        AF_OD(I2C1_SCL);
        AF_OD(I2C1_SDA);
        __HAL_RCC_I2C1_CLK_ENABLE();
    } else if (h->Instance == I2C2) {
        AF_OD(I2C2_SCL);
        AF_OD(I2C2_SDA);
        __HAL_RCC_I2C2_CLK_ENABLE();
    }
}

void HAL_I2C_MspDeInit(I2C_HandleTypeDef *h)
{
    /* os pinos são tratados por i2c_bus.c (sequência de desligar o sensor) */
    if (h->Instance == I2C1) __HAL_RCC_I2C1_CLK_DISABLE();
    else if (h->Instance == I2C2) __HAL_RCC_I2C2_CLK_DISABLE();
}

void HAL_ETH_MspInit(ETH_HandleTypeDef *h)
{
    (void)h;
    __HAL_RCC_ETH_CLK_ENABLE();
    __HAL_RCC_ETHTX_CLK_ENABLE();
    __HAL_RCC_ETHRX_CLK_ENABLE();
    AF_PP(ETH_REF_CLK, GPIO_NOPULL);
    AF_PP(ETH_MDIO, GPIO_NOPULL);
    AF_PP(ETH_MDC, GPIO_NOPULL);
    AF_PP(ETH_CRS_DV, GPIO_NOPULL);
    AF_PP(ETH_RXD0, GPIO_NOPULL);
    AF_PP(ETH_RXD1, GPIO_NOPULL);
    AF_PP(ETH_TX_EN, GPIO_NOPULL);
    AF_PP(ETH_TXD0, GPIO_NOPULL);
    AF_PP(ETH_TXD1, GPIO_NOPULL);
    irq(ETH_IRQn);
}
