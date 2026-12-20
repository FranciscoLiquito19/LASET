/* Base de tempo da HAL no TIM6 (1 kHz). O SysTick é do FreeRTOS (port.c do Cortex-M33),
 * por isso a HAL não o pode usar. A interrupção não chama a API do FreeRTOS e fica com a
 * prioridade TICK_INT_PRIORITY (stm32h5xx_hal_conf.h): os tempos máximos da HAL
 * continuam a contar mesmo dentro das secções críticas do FreeRTOS. */
#include "placa.h"

static TIM_HandleTypeDef htim6;

HAL_StatusTypeDef HAL_InitTick(uint32_t prioridade)
{
    if (prioridade >= (1UL << __NVIC_PRIO_BITS)) return HAL_ERROR;
    __HAL_RCC_TIM6_CLK_ENABLE();
    /* com APB1 sem divisor, o TIM6 conta à frequência do PCLK1 */
    uint32_t f = HAL_RCC_GetPCLK1Freq();
    htim6.Instance = TIM6;
    htim6.Init.Prescaler = f / 1000000U - 1U;                 /* 1 MHz */
    htim6.Init.Period = 1000000U / (1000U / (uint32_t)uwTickFreq) - 1U;
    htim6.Init.CounterMode = TIM_COUNTERMODE_UP;
    htim6.Init.ClockDivision = TIM_CLOCKDIVISION_DIV1;
    htim6.Init.AutoReloadPreload = TIM_AUTORELOAD_PRELOAD_DISABLE;
    if (HAL_TIM_Base_Init(&htim6) != HAL_OK) return HAL_ERROR;
    HAL_NVIC_SetPriority(TIM6_IRQn, prioridade, 0);
    HAL_NVIC_EnableIRQ(TIM6_IRQn);
    uwTickPrio = prioridade;
    return HAL_TIM_Base_Start_IT(&htim6);
}

void HAL_SuspendTick(void) { __HAL_TIM_DISABLE_IT(&htim6, TIM_IT_UPDATE); }
void HAL_ResumeTick(void)  { __HAL_TIM_ENABLE_IT(&htim6, TIM_IT_UPDATE); }

void TIM6_IRQHandler(void)
{
    if (__HAL_TIM_GET_FLAG(&htim6, TIM_FLAG_UPDATE)) {
        __HAL_TIM_CLEAR_FLAG(&htim6, TIM_FLAG_UPDATE);
        HAL_IncTick();
    }
}
