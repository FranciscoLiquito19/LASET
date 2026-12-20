/* Três saídas PWM a 50 Hz (RF15). Comando: canal 0-2 no cabeçalho, largura do impulso
 * em microssegundos nos dados (uint16, little-endian); 0 desliga a saída. Sem comandos
 * durante TIMEOUT_MS, as saídas passam ao valor seguro (Capítulo 5).
 *
 * Canais: 0 = PWM1 (TIM15_CH2), 1 = PWM2 (TIM15_CH1), 2 = PWM3 (TIM4_CH2).
 * Paragem: a entrada de falha (BKIN do TIM15, ativa a 0) desliga PWM1 e PWM2 por
 * hardware. O TIM4 não tem BKIN: a interrupção de paragem do TIM15 (prioridade
 * PRIO_IRQ_PWM_PARAGEM, acima das secções críticas do FreeRTOS) força o PWM3 a 0 (modo
 * "inativo forçado"), menos de um microssegundo depois. */
#include "placa.h"
#include "app.h"
#include "task.h"
#include "timers.h"

#define TIMEOUT_MS   1000
#define MIN_US       500
#define MAX_US       2500

typedef struct { TIM_HandleTypeDef *h; uint32_t canal; } saida_pwm_t;
static const saida_pwm_t SAIDAS[3] = {
    { &htim_pwm12, PWM1_CANAL }, { &htim_pwm12, PWM2_CANAL }, { &htim_pwm3, PWM3_CANAL } };
static uint16_t seguro_us[3] = { 0, 0, 0 };        /* sem impulso; configurável */
static volatile TickType_t ultimo;
static volatile uint8_t em_seguro = 1;
static volatile uint32_t paragens;                  /* número de paragens por falha */
static TimerHandle_t vigia;
static StaticTimer_t vigia_mem;

static void aplicar(int canal, uint16_t us)
{
    __HAL_TIM_SET_COMPARE(SAIDAS[canal].h, SAIDAS[canal].canal, (uint32_t)us * 2U);   /* 0,5 us por contagem */
}

/* Modo de saída do PWM3 (TIM4_CH2, campo OC2M de CCMR1): PWM1 ou inativo forçado. */
static void pwm3_modo(uint32_t modo)
{
    MODIFY_REG(TIM4->CCMR1, TIM_CCMR1_OC2M, modo << 8);
}

/* Interrupção de paragem do TIM15 (BKIN). O hardware já desligou PWM1 e PWM2. */
void pwm_paragem_irq(void)
{
    if (__HAL_TIM_GET_FLAG(&htim_pwm12, TIM_FLAG_BREAK) &&
        __HAL_TIM_GET_IT_SOURCE(&htim_pwm12, TIM_IT_BREAK)) {
        pwm3_modo(TIM_OCMODE_FORCED_INACTIVE);
        /* a interrupção fica desligada até ao rearme: com a falha ativa o indicador não
         * se deixa limpar e a interrupção repetir-se-ia sem parar */
        __HAL_TIM_DISABLE_IT(&htim_pwm12, TIM_IT_BREAK);
        paragens++;
    }
}

static void cb_vigia(TimerHandle_t t)
{
    (void)t;
    if (!em_seguro && (xTaskGetTickCount() - ultimo) > pdMS_TO_TICKS(TIMEOUT_MS)) {
        for (int i = 0; i < 3; i++) aplicar(i, seguro_us[i]);
        em_seguro = 1;
    }
}

/* Depois de uma paragem, o hardware deixa PWM1 e PWM2 desligados (MOE = 0), o PWM3 fica
 * forçado a 0 e o indicador de paragem fica preso. Só se volta a ligar num comando novo
 * e se a entrada de falha já tiver voltado ao nível alto: uma falha transitória (por
 * exemplo durante o arranque da alimentação isolada) não deixa o PWM desligado até ao
 * próximo reset. */
static int parado(void)
{
    return !(htim_pwm12.Instance->BDTR & TIM_BDTR_MOE) || __HAL_TIM_GET_FLAG(&htim_pwm12, TIM_FLAG_BREAK);
}

static int rearmar(void)
{
    if (!parado()) return 0;
    if (HAL_GPIO_ReadPin(PWM_FALHA_PORTA, PWM_FALHA_PINO) == GPIO_PIN_RESET) return -1;
    /* Sem a interrupção, só esta função mexe no modo do PWM3 (não há escrita concorrente
     * no CCMR1). A interrupção é a última coisa a ligar: se a falha voltar a qualquer
     * momento depois disso, o hardware tira o MOE e a interrupção força o PWM3 a 0; se
     * voltar antes, o indicador fica ativo, a interrupção dispara logo ao ser ligada e a
     * confirmação no fim devolve erro. */
    __HAL_TIM_DISABLE_IT(&htim_pwm12, TIM_IT_BREAK);
    __HAL_TIM_CLEAR_FLAG(&htim_pwm12, TIM_FLAG_BREAK);
    if (__HAL_TIM_GET_FLAG(&htim_pwm12, TIM_FLAG_BREAK)) return -1;         /* voltou entretanto */
    __HAL_TIM_MOE_ENABLE(&htim_pwm12);
    pwm3_modo(TIM_OCMODE_PWM1);
    __HAL_TIM_ENABLE_IT(&htim_pwm12, TIM_IT_BREAK);
    return parado() ? -1 : 0;
}

int pwm_comando(const mensagem_t *m)
{
    if (m->c.canal > 2 || m->c.comprimento < 2) return -1;
    uint16_t us = (uint16_t)(m->dados[0] | m->dados[1] << 8);
    if (us != 0 && (us < MIN_US || us > MAX_US)) return -2;
    aplicar(m->c.canal, us);
    ultimo = xTaskGetTickCount();
    em_seguro = 0;
    if (rearmar() != 0) return -3;   /* falha ainda ativa: saídas desligadas */
    return 0;
}

uint32_t pwm_paragens(void) { return paragens; }

void pwm_iniciar(void)
{
    for (int i = 0; i < 3; i++) aplicar(i, 0);
    /* a interrupção de paragem liga-se antes de as saídas arrancarem: uma falha já
     * presente no arranque também força o PWM3 a 0 */
    __HAL_TIM_CLEAR_FLAG(&htim_pwm12, TIM_FLAG_BREAK);
    __HAL_TIM_ENABLE_IT(&htim_pwm12, TIM_IT_BREAK);
    for (int i = 0; i < 3; i++)
        if (HAL_TIM_PWM_Start(SAIDAS[i].h, SAIDAS[i].canal) != HAL_OK) Error_Handler();
    vigia = xTimerCreateStatic("vigia_pwm", pdMS_TO_TICKS(100), pdTRUE, NULL, cb_vigia, &vigia_mem);
    if (vigia == NULL || xTimerStart(vigia, 0) != pdPASS) Error_Handler();
}
