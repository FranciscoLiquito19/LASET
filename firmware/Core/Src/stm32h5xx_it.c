/* Rotinas de interrupção e de falha. O SysTick, o PendSV e o SVC são do FreeRTOS
 * (port.c); a base de tempo da HAL é o TIM6 (stm32h5xx_hal_timebase_tim.c). */
#include "placa.h"

void sincronizacao_tim2_irq(void);
void pwm_paragem_irq(void);
int flash_ecc_config(int em_nmi);
int flash_ecc_nmi_atrasada(void);
extern volatile uint8_t flash_lendo, flash_erro;
extern const uint8_t __config_ini[], __config_fim[];

/* Erro duplo de ECC nos setores da configuração (flash_config.c): marca o erro, limpa o
 * indicador e deixa a leitura continuar. Também se aceita a NMI de um erro que a leitura
 * já tinha visto e limpado. Qualquer outra NMI é fatal. */
void NMI_Handler(void)
{
    if (flash_ecc_config(1) || flash_ecc_nmi_atrasada()) return;
    Error_Handler();
}

void HardFault_Handler(void)  { Error_Handler(); }
void MemManage_Handler(void)  { Error_Handler(); }
void UsageFault_Handler(void) { Error_Handler(); }
void SecureFault_Handler(void) { Error_Handler(); }
void DebugMon_Handler(void)   {}

/* Falha de barramento: só se for uma leitura precisa dentro dos setores da configuração,
 * durante a leitura protegida, salta a instrução que falhou (16 ou 32 bits) e marca o
 * erro. Qualquer outra (por exemplo de outra tarefa que interrompeu a releitura) pára. */
void BusFault_C(uint32_t *quadro)
{
    uint32_t cfsr = SCB->CFSR, bfar = SCB->BFAR;
    if (flash_lendo && (cfsr & SCB_CFSR_PRECISERR_Msk) && (cfsr & SCB_CFSR_BFARVALID_Msk) &&
        bfar >= (uint32_t)__config_ini && bfar < (uint32_t)__config_fim) {
        uint16_t ins = *(const uint16_t *)quadro[6];          /* PC empilhado */
        quadro[6] += ((ins >> 11) >= 0x1DU) ? 4U : 2U;       /* instrução Thumb-2 de 32 bits? */
        (void)flash_ecc_config(0);
        flash_erro = 1;
        SCB->CFSR = SCB_CFSR_PRECISERR_Msk | SCB_CFSR_BFARVALID_Msk;   /* limpa (escrever 1) */
        return;
    }
    Error_Handler();
}

__attribute__((naked)) void BusFault_Handler(void)
{
    __asm volatile(
        "tst lr, #4      \n"
        "ite eq          \n"
        "mrseq r0, msp   \n"
        "mrsne r0, psp   \n"
        "b BusFault_C    \n");
}

void FDCAN1_IT0_IRQHandler(void) { HAL_FDCAN_IRQHandler(&hfdcan1); }
void FDCAN2_IT0_IRQHandler(void) { HAL_FDCAN_IRQHandler(&hfdcan2); }
void TIM2_IRQHandler(void)       { sincronizacao_tim2_irq(); }
void TIM15_IRQHandler(void)      { pwm_paragem_irq(); }
void USART6_IRQHandler(void)     { HAL_UART_IRQHandler(&huart_rs232); }
void USART2_IRQHandler(void)     { HAL_UART_IRQHandler(&huart_rs485); }
void UART7_IRQHandler(void)      { HAL_UART_IRQHandler(&huart_gps); }
void ETH_IRQHandler(void)        { HAL_ETH_IRQHandler(&heth); }
