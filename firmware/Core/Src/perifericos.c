/* Iniciação dos periféricos (o equivalente ao que o CubeMX gera em main.c). */
#include "placa.h"
#include "config.h"

FDCAN_HandleTypeDef hfdcan1, hfdcan2;
TIM_HandleTypeDef   htim_pwm12, htim_pwm3, htim_pps;
UART_HandleTypeDef  huart_rs232, huart_rs485, huart_gps;
#if defined(PLACA_NUCLEO)
UART_HandleTypeDef  huart_consola;
#endif
I2C_HandleTypeDef   hi2c1, hi2c2;

static void saida(GPIO_TypeDef *porta, uint16_t pino, GPIO_PinState inicial)
{
    GPIO_InitTypeDef g = {0};
    HAL_GPIO_WritePin(porta, pino, inicial);    /* nível antes do modo: sem impulsos */
    g.Pin = pino;
    g.Mode = GPIO_MODE_OUTPUT_PP;
    g.Pull = GPIO_NOPULL;
    g.Speed = GPIO_SPEED_FREQ_LOW;
    HAL_GPIO_Init(porta, &g);
}

static void entrada(GPIO_TypeDef *porta, uint16_t pino, uint32_t pull)
{
    GPIO_InitTypeDef g = {0};
    g.Pin = pino;
    g.Mode = GPIO_MODE_INPUT;
    g.Pull = pull;
    HAL_GPIO_Init(porta, &g);
}

/* Os pinos que não são configurados aqui nem nos periféricos ficam no estado de reset
 * do H5 (analógico), o de menor consumo. É o caso dos GPIO1-6 do J13, ainda sem uso. */
static void gpio_iniciar(void)
{
    __HAL_RCC_GPIOA_CLK_ENABLE(); __HAL_RCC_GPIOB_CLK_ENABLE(); __HAL_RCC_GPIOC_CLK_ENABLE();
    __HAL_RCC_GPIOD_CLK_ENABLE(); __HAL_RCC_GPIOE_CLK_ENABLE(); __HAL_RCC_GPIOH_CLK_ENABLE();
#if defined(PLACA_NUCLEO)
    __HAL_RCC_GPIOG_CLK_ENABLE();               /* Ethernet da NUCLEO em PG11/PG13 */
#endif
    saida(LED_PORTA, LED_PINO, GPIO_PIN_RESET);
    saida(CAN1_SILENT_PORTA, CAN1_SILENT_PINO, GPIO_PIN_RESET);   /* modo normal */
    saida(CAN2_SILENT_PORTA, CAN2_SILENT_PINO, GPIO_PIN_RESET);
    /* sensores I2C desligados (1) até i2c_bus_iniciar() */
    saida(I2C1_PWR_PORTA, I2C1_PWR_PINO, GPIO_PIN_SET);
    saida(I2C2_PWR_PORTA, I2C2_PWR_PINO, GPIO_PIN_SET);
    /* PHY em reset até a tarefa da Ethernet o libertar (eth.c) */
    saida(ETH_NRST_PORTA, ETH_NRST_PINO, GPIO_PIN_RESET);
    /* power-good: na PCB há pull-up externo; o interno evita uma entrada solta na NUCLEO */
    entrada(PG_5V_PORTA, PG_5V_PINO, GPIO_PULLUP);
    entrada(PG_3V3_PORTA, PG_3V3_PINO, GPIO_PULLUP);
}

/* FDCAN: núcleo a 80 MHz. Arbitragem 1 Mbit/s = 80 tq (1 + 63 + 16), ponto de
 * amostragem a 80 %. Dados 8 Mbit/s = 10 tq (1 + 7 + 2), amostragem a 80 %, com
 * compensação do atraso do transceiver (TDC). No H5 a RAM de mensagens tem uma
 * disposição fixa por controlador: FIFO de receção 0 e fila de transmissão com 3
 * elementos de 64 bytes cada. A rotina de interrupção esvazia a FIFO de uma vez. */
static void fdcan_iniciar(FDCAN_HandleTypeDef *h, FDCAN_GlobalTypeDef *inst, uint32_t modo)
{
    h->Instance = inst;
    h->Init.ClockDivider = FDCAN_CLOCK_DIV1;
    h->Init.FrameFormat = FDCAN_FRAME_FD_BRS;
    h->Init.Mode = modo;
    h->Init.AutoRetransmission = ENABLE;
    h->Init.TransmitPause = DISABLE;
    h->Init.ProtocolException = ENABLE;
    h->Init.NominalPrescaler = 1;
    h->Init.NominalSyncJumpWidth = 16;
    h->Init.NominalTimeSeg1 = 63;
    h->Init.NominalTimeSeg2 = 16;
    h->Init.DataPrescaler = 1;
    h->Init.DataSyncJumpWidth = 2;
    h->Init.DataTimeSeg1 = 7;
    h->Init.DataTimeSeg2 = 2;
    h->Init.StdFiltersNbr = 0;
    h->Init.ExtFiltersNbr = 0;
    h->Init.TxFifoQueueMode = FDCAN_TX_FIFO_OPERATION;
    if (HAL_FDCAN_Init(h) != HAL_OK) Error_Handler();
    /* aceita todas as tramas na FIFO 0; o encaminhamento decide o destino */
    if (HAL_FDCAN_ConfigGlobalFilter(h, FDCAN_ACCEPT_IN_RX_FIFO0, FDCAN_ACCEPT_IN_RX_FIFO0,
                                     FDCAN_REJECT_REMOTE, FDCAN_REJECT_REMOTE) != HAL_OK) Error_Handler();
    if (HAL_FDCAN_ConfigTxDelayCompensation(h, h->Init.DataPrescaler * h->Init.DataTimeSeg1, 0) != HAL_OK) Error_Handler();
    if (HAL_FDCAN_EnableTxDelayCompensation(h) != HAL_OK) Error_Handler();
}

void can_configurar(uint32_t modo)
{
    if (hfdcan1.Instance) (void)HAL_FDCAN_DeInit(&hfdcan1);
    if (hfdcan2.Instance) (void)HAL_FDCAN_DeInit(&hfdcan2);
    fdcan_iniciar(&hfdcan1, FDCAN1, modo);
    fdcan_iniciar(&hfdcan2, FDCAN2, modo);
}

/* PWM a 50 Hz com resolução de 0,5 us: 240 MHz / 120 = 2 MHz; período 40000. */
static void pwm_base(TIM_HandleTypeDef *h, TIM_TypeDef *inst)
{
    h->Instance = inst;
    h->Init.Prescaler = 119;
    h->Init.CounterMode = TIM_COUNTERMODE_UP;
    h->Init.Period = 39999;
    h->Init.ClockDivision = TIM_CLOCKDIVISION_DIV1;
    h->Init.RepetitionCounter = 0;
    h->Init.AutoReloadPreload = TIM_AUTORELOAD_PRELOAD_ENABLE;
    if (HAL_TIM_PWM_Init(h) != HAL_OK) Error_Handler();
}

static void pwm_canal(TIM_HandleTypeDef *h, uint32_t canal)
{
    TIM_OC_InitTypeDef oc = {0};
    oc.OCMode = TIM_OCMODE_PWM1;
    oc.Pulse = 0;                                  /* nível baixo até haver comando válido */
    oc.OCPolarity = TIM_OCPOLARITY_HIGH;
    oc.OCNPolarity = TIM_OCNPOLARITY_HIGH;
    oc.OCFastMode = TIM_OCFAST_DISABLE;
    oc.OCIdleState = TIM_OCIDLESTATE_RESET;
    oc.OCNIdleState = TIM_OCNIDLESTATE_RESET;
    if (HAL_TIM_PWM_ConfigChannel(h, &oc, canal) != HAL_OK) Error_Handler();
}

/* TIM15: PWM1 (CH2) e PWM2 (CH1), com a entrada de paragem BKIN (PE3) ativa a nível
 * baixo: a falha da carga ou a falta de alimentação do isolador desligam as saídas por
 * hardware (MOE = 0, saídas no estado de repouso, 0). TIM4: PWM3 (CH2), parado por
 * firmware na interrupção de paragem do TIM15 (pwm.c). */
static void pwm_iniciar_hw(void)
{
    TIM_BreakDeadTimeConfigTypeDef br = {0};
    pwm_base(&htim_pwm12, TIM15);
    pwm_canal(&htim_pwm12, PWM1_CANAL);
    pwm_canal(&htim_pwm12, PWM2_CANAL);
    br.OffStateRunMode = TIM_OSSR_ENABLE;
    br.OffStateIDLEMode = TIM_OSSI_ENABLE;
    br.LockLevel = TIM_LOCKLEVEL_OFF;
    br.DeadTime = 0;
    br.BreakState = TIM_BREAK_ENABLE;
    br.BreakPolarity = TIM_BREAKPOLARITY_LOW;
    br.BreakFilter = 15;                           /* ignora picos curtos */
    br.BreakAFMode = TIM_BREAK_AFMODE_INPUT;
    br.AutomaticOutput = TIM_AUTOMATICOUTPUT_DISABLE;  /* rearme por software */
    if (HAL_TIMEx_ConfigBreakDeadTime(&htim_pwm12, &br) != HAL_OK) Error_Handler();

    pwm_base(&htim_pwm3, TIM4);
    pwm_canal(&htim_pwm3, PWM3_CANAL);
}

/* TIM2 (32 bits a 240 MHz): captura do flanco ascendente do PPS em PA0 (TIM2_CH1). */
static void pps_iniciar_hw(void)
{
    TIM_IC_InitTypeDef ic = {0};
    htim_pps.Instance = TIM2;
    htim_pps.Init.Prescaler = 0;
    htim_pps.Init.CounterMode = TIM_COUNTERMODE_UP;
    htim_pps.Init.Period = 0xFFFFFFFF;
    htim_pps.Init.ClockDivision = TIM_CLOCKDIVISION_DIV1;
    htim_pps.Init.AutoReloadPreload = TIM_AUTORELOAD_PRELOAD_DISABLE;
    if (HAL_TIM_IC_Init(&htim_pps) != HAL_OK) Error_Handler();
    ic.ICPolarity = TIM_INPUTCHANNELPOLARITY_RISING;
    ic.ICSelection = TIM_ICSELECTION_DIRECTTI;
    ic.ICPrescaler = TIM_ICPSC_DIV1;
    ic.ICFilter = 4;
    if (HAL_TIM_IC_ConfigChannel(&htim_pps, &ic, TIM_CHANNEL_1) != HAL_OK) Error_Handler();
}

static void uart_iniciar(UART_HandleTypeDef *h, USART_TypeDef *inst, uint32_t baud)
{
    h->Instance = inst;
    h->Init.BaudRate = baud;
    h->Init.WordLength = UART_WORDLENGTH_8B;
    h->Init.StopBits = UART_STOPBITS_1;
    h->Init.Parity = UART_PARITY_NONE;
    h->Init.Mode = UART_MODE_TX_RX;
    h->Init.HwFlowCtl = UART_HWCONTROL_NONE;
    h->Init.OverSampling = UART_OVERSAMPLING_8;   /* folga para 1 Mbit/s e mais */
    h->Init.OneBitSampling = UART_ONE_BIT_SAMPLE_DISABLE;
    h->Init.ClockPrescaler = UART_PRESCALER_DIV1;
    h->AdvancedInit.AdvFeatureInit = UART_ADVFEATURE_NO_INIT;
}

/* As velocidades do RS232 e do RS485 vêm da configuração gravada. Se o UART as recusar,
 * usa-se a de fábrica em vez de parar: uma configuração má na flash não pode impedir o
 * arranque (sobreviveria a reprogramar o firmware). */
static void uarts_iniciar(void)
{
    config_t fabrica;
    config_omissao(&fabrica);
    uart_iniciar(&huart_rs232, USART6, config_atual.baud_rs232);   /* RF02: 500 kbit/s e 1 Mbit/s */
    if (HAL_UART_Init(&huart_rs232) != HAL_OK) {
        uart_iniciar(&huart_rs232, USART6, fabrica.baud_rs232);
        if (HAL_UART_Init(&huart_rs232) != HAL_OK) Error_Handler();
    }
    uart_iniciar(&huart_rs485, USART2, config_atual.baud_rs485);   /* DE controlado pelo periférico */
    if (HAL_RS485Ex_Init(&huart_rs485, UART_DE_POLARITY_HIGH, 8, 8) != HAL_OK) {
        uart_iniciar(&huart_rs485, USART2, fabrica.baud_rs485);
        if (HAL_RS485Ex_Init(&huart_rs485, UART_DE_POLARITY_HIGH, 8, 8) != HAL_OK) Error_Handler();
    }
    uart_iniciar(&huart_gps, UART7, 9600);                         /* NMEA a 9600 baud por omissão */
    if (HAL_UART_Init(&huart_gps) != HAL_OK) Error_Handler();
#if defined(PLACA_NUCLEO)
    uart_iniciar(&huart_consola, USART3, 115200);
    if (HAL_UART_Init(&huart_consola) != HAL_OK) Error_Handler();
#endif
}

void perifericos_iniciar(void)
{
    gpio_iniciar();
#if defined(LASET_CAN_LOOPBACK)
    can_configurar(FDCAN_MODE_INTERNAL_LOOPBACK);
#else
    can_configurar(FDCAN_MODE_NORMAL);
#endif
    pwm_iniciar_hw();
    pps_iniciar_hw();
    uarts_iniciar();
    /* liga os dois sensores I2C: nesta altura o 3,3 V já está estável */
    i2c_bus_iniciar();
}
