/* Relógios, memória (MPU e ICACHE) e tratamento de erros fatais.
 *
 * Relógios (STM32H563, VOS0): PLL1 com VCO de 480 MHz.
 *   PLL1P = 240 MHz -> SYSCLK, HCLK e os três APB (temporizadores a 240 MHz).
 *   PLL1Q =  80 MHz -> FDCAN: 1 Mbit/s na arbitragem e 8 Mbit/s nos dados (Capítulo 5).
 * Fica abaixo dos 250 MHz máximos e mantém as contas dos temporizadores (PWM, PPS). */
#include "placa.h"

void sistema_relogios(void)
{
    RCC_OscInitTypeDef osc = {0};
    RCC_ClkInitTypeDef clk = {0};
    RCC_PeriphCLKInitTypeDef per = {0};

    __HAL_PWR_VOLTAGESCALING_CONFIG(PWR_REGULATOR_VOLTAGE_SCALE0);
    while (!__HAL_PWR_GET_FLAG(PWR_FLAG_VOSRDY)) {}

    osc.OscillatorType = RCC_OSCILLATORTYPE_HSE;
#if defined(PLACA_NUCLEO)
    osc.HSEState = RCC_HSE_BYPASS_DIGITAL;  /* 8 MHz do MCO do ST-LINK */
    osc.PLL.PLLM = 2;                       /* 4 MHz na entrada do PLL */
    osc.PLL.PLLN = 120;                     /* VCO 480 MHz */
#else
    osc.HSEState = RCC_HSE_ON;              /* cristal Y1 de 25 MHz */
    osc.PLL.PLLM = 5;                       /* 5 MHz na entrada do PLL */
    osc.PLL.PLLN = 96;                      /* VCO 480 MHz */
#endif
    osc.PLL.PLLState = RCC_PLL_ON;
    osc.PLL.PLLSource = RCC_PLL1_SOURCE_HSE;
    osc.PLL.PLLRGE = RCC_PLL1_VCIRANGE_2;   /* 4 a 8 MHz */
    osc.PLL.PLLVCOSEL = RCC_PLL1_VCORANGE_WIDE;
    osc.PLL.PLLFRACN = 0;
    osc.PLL.PLLP = 2;                       /* 240 MHz */
    osc.PLL.PLLQ = 6;                       /* 80 MHz -> FDCAN */
    osc.PLL.PLLR = 2;
    if (HAL_RCC_OscConfig(&osc) != HAL_OK) Error_Handler();

    clk.ClockType = RCC_CLOCKTYPE_HCLK | RCC_CLOCKTYPE_SYSCLK | RCC_CLOCKTYPE_PCLK1 |
                    RCC_CLOCKTYPE_PCLK2 | RCC_CLOCKTYPE_PCLK3;
    clk.SYSCLKSource = RCC_SYSCLKSOURCE_PLLCLK;
    clk.AHBCLKDivider = RCC_SYSCLK_DIV1;
    clk.APB1CLKDivider = RCC_HCLK_DIV1;
    clk.APB2CLKDivider = RCC_HCLK_DIV1;
    clk.APB3CLKDivider = RCC_HCLK_DIV1;
    if (HAL_RCC_ClockConfig(&clk, FLASH_LATENCY_5) != HAL_OK) Error_Handler();
    __HAL_FLASH_SET_PROGRAM_DELAY(FLASH_PROGRAMMING_DELAY_2);   /* para 240 MHz em VOS0 */

    per.PeriphClockSelection = RCC_PERIPHCLK_FDCAN;
    per.FdcanClockSelection = RCC_FDCANCLKSOURCE_PLL1Q;
    if (HAL_RCCEx_PeriphCLKConfig(&per) != HAL_OK) Error_Handler();
}

/* Setores da configuração (flash_config.c): sem cache. A leitura tem de ir sempre à
 * flash, para a cópia relida depois de gravar ser a verdadeira e para um erro de ECC
 * chegar ao CPU. A ICACHE respeita os atributos da MPU. */
extern const uint8_t __config_ini[], __config_fim[];

static void sistema_mpu(void)
{
    MPU_Attributes_InitTypeDef a = {0};
    MPU_Region_InitTypeDef r = {0};
    HAL_MPU_Disable();
    a.Number = MPU_ATTRIBUTES_NUMBER0;
    a.Attributes = INNER_OUTER(MPU_NOT_CACHEABLE);
    HAL_MPU_ConfigMemoryAttributes(&a);
    r.Enable = MPU_REGION_ENABLE;
    r.Number = MPU_REGION_NUMBER0;
    r.BaseAddress = (uint32_t)__config_ini;
    r.LimitAddress = (uint32_t)__config_fim - 1U;
    r.AttributesIndex = MPU_ATTRIBUTES_NUMBER0;
    r.AccessPermission = MPU_REGION_ALL_RW;
    r.DisableExec = MPU_INSTRUCTION_ACCESS_DISABLE;
    r.IsShareable = MPU_ACCESS_NOT_SHAREABLE;
    HAL_MPU_ConfigRegion(&r);
    HAL_MPU_Enable(MPU_PRIVILEGED_DEFAULT);       /* o resto do mapa fica como por omissão */
}

void sistema_memoria(void)
{
    sistema_mpu();
    SCB->SHCSR |= SCB_SHCSR_BUSFAULTENA_Msk | SCB_SHCSR_MEMFAULTENA_Msk | SCB_SHCSR_USGFAULTENA_Msk;
    /* ICACHE em 2 vias (o modo recomendado para código na flash interna) */
    if (HAL_ICACHE_ConfigAssociativityMode(ICACHE_2WAYS) != HAL_OK) Error_Handler();
    if (HAL_ICACHE_Enable() != HAL_OK) Error_Handler();
}

/* Erro fatal: pára tudo e pisca o LED depressa. O vigilante (IWDG, main.c), se já
 * estiver ligado, reinicia a unidade em 4 s. */
void Error_Handler(void)
{
    __disable_irq();
    for (;;) {
        LED_PORTA->ODR ^= LED_PINO;
        for (volatile uint32_t i = 0; i < 2000000U; i++) {}
    }
}
