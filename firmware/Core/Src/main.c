/* Gateway multiprotocolo LASET: arranque. */
#include "placa.h"
#include "app.h"
#include "task.h"

static StaticTask_t estado_tcb;
static StackType_t estado_pilha[512];

/* Vigilante independente (IWDG, LSI de 32 kHz / 64, 2000 contagens = 4 s). Liga-se logo
 * no arranque, para cobrir também a iniciação dos periféricos, e depois é alimentado pela
 * tarefa de estado, a de prioridade mais baixa: se outra tarefa ou uma interrupção prender
 * o CPU, ou se o código cair no Error_Handler, a unidade reinicia sozinha em 4 s. Pára
 * enquanto o depurador tem o CPU parado. */
IWDG_HandleTypeDef hiwdg;

static void vigilante_iniciar(void)
{
    __HAL_DBGMCU_FREEZE_IWDG();
    hiwdg.Instance = IWDG;
    hiwdg.Init.Prescaler = IWDG_PRESCALER_64;
    hiwdg.Init.Reload = 2000;
    hiwdg.Init.Window = IWDG_WINDOW_DISABLE;
    hiwdg.Init.EWI = 0;
    if (HAL_IWDG_Init(&hiwdg) != HAL_OK) Error_Handler();
}

/* LED a piscar a 2 Hz e, a cada 5 s, o estado na consola */
static void tarefa_estado(void *arg)
{
    (void)arg;
    uint32_t n = 0;
    for (;;) {
        (void)HAL_IWDG_Refresh(&hiwdg);      /* alimenta o vigilante */
        HAL_GPIO_TogglePin(LED_PORTA, LED_PINO);
        vTaskDelay(pdMS_TO_TICKS(250));
        if (++n % 20 == 0) {
            uint32_t f;
            int64_t utc;
            int ok = sincronizacao_estado(&f, &utc);
            /* a newlib-nano não imprime long long: o UTC (segundos desde 1970) cabe em long
             * até 2038 */
            consola_printf("\r\n[%lu s] sincronizado: %s, f(TIM2) = %lu Hz, UTC = %ld\r\n",
                           (unsigned long)(xTaskGetTickCount() / configTICK_RATE_HZ), ok ? "sim" : "não",
                           (unsigned long)f, (long)utc);
            encaminhamento_estado();
            eth_estado();
            serie_estado();
            if (pwm_paragens())
                consola_printf("PWM: %lu paragens pela entrada de falha\r\n", (unsigned long)pwm_paragens());
            if (can_bus_off[0] || can_bus_off[1])
                consola_printf("CAN FD: bus-off recuperados FDCAN1 %lu, FDCAN2 %lu\r\n",
                               (unsigned long)can_bus_off[0], (unsigned long)can_bus_off[1]);
            if (can_perdidas[0] || can_perdidas[1])
                consola_printf("CAN FD: tramas perdidas (FIFO cheia) FDCAN1 %lu, FDCAN2 %lu\r\n",
                               (unsigned long)can_perdidas[0], (unsigned long)can_perdidas[1]);
        }
    }
}

int main(void)
{
    HAL_Init();
    HAL_NVIC_SetPriorityGrouping(NVIC_PRIORITYGROUP_4);   /* só preempção, como pede o FreeRTOS */
    sistema_memoria();
    sistema_relogios();
    vigilante_iniciar();
    config_carregar();             /* as velocidades série vêm da configuração */
    perifericos_iniciar();
    consola_printf("\r\nLASET gateway %s (%s), SYSCLK %lu Hz\r\n", FIRMWARE_VERSAO,
#if defined(PLACA_NUCLEO)
                   "NUCLEO-H563ZI",
#else
                   "PCB LASET v2",
#endif
                   (unsigned long)HAL_RCC_GetSysClockFreq());
    if (__HAL_RCC_GET_FLAG(RCC_FLAG_IWDGRST)) consola_printf("reinício pelo vigilante (o firmware tinha parado)\r\n");
    __HAL_RCC_CLEAR_RESET_FLAGS();
    consola_printf("configuração: %s%s\r\n", config_carregada_da_flash() ? "da flash" : "de fábrica",
                   config_houve_erro_flash() ? " (uma cópia na flash estava estragada e foi ignorada)" : "");
    can_autoteste();

    consola_iniciar();
    encaminhamento_iniciar();      /* as filas têm de existir antes de ativar as receções */
    config_iniciar();
    can_arrancar();
    serie_iniciar();
    eth_iniciar();
    sincronizacao_iniciar();
    pwm_iniciar();
    xTaskCreateStatic(tarefa_estado, "estado", sizeof estado_pilha / sizeof estado_pilha[0], NULL, 1,
                      estado_pilha, &estado_tcb);
    vTaskStartScheduler();
    Error_Handler();
}

void vApplicationStackOverflowHook(TaskHandle_t t, char *nome)
{
    (void)t;
    (void)nome;
    Error_Handler();
}
