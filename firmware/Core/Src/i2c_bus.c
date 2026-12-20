/* Operações I2C pedidas pelo PC (RF01). Escrita: tipo DADOS, endereço de 7 bits no
 * cabeçalho, bytes nos dados. Leitura: tipo PEDIDO, dados[0] = número de bytes a ler e,
 * se existirem, dados[1..] são escritos antes (por exemplo o registo a ler; com 1 ou 2
 * bytes usa-se o início repetido). Tempo máximo de 20 ms por operação (64 bytes a
 * 100 kHz levam cerca de 6 ms).
 *
 * Alimentação do sensor: tipo CONFIG para a interface I2C, dados[0] = 1 liga e 0 desliga;
 * sem dados só lê o estado. A resposta (CONFIRMACAO) traz o estado em dados[0]. Com o
 * sensor desligado, as leituras e escritas respondem ERRO.
 *
 * Os pull-ups de SCL/SDA (2,2k) estão na rede comutada (I2C1_3V3, I2C2_3V3). Com o sensor
 * desligado, essa rede está a 0 V (R65/R66), por isso o MCU nunca pode pôr SCL/SDA a 1:
 * alimentaria o sensor pelos díodos de proteção dele e do PRTR5V0U2X. Desligar:
 *   1. desliga o periférico I2C;
 *   2. SCL e depois SDA a 0 (saída em dreno aberto). Mudar SDA com SCL a 0 não gera START
 *      nem STOP. Os pull-ups passam a descarregar a rede comutada (2,2k || 2,2k || 10k com
 *      1,1 uF: tau ~ 1 ms em vez dos 11 ms só com R65);
 *   3. corta a alimentação (PWR a 1).
 * Ligar:
 *   1. SCL e SDA em alta impedância (modo analógico): sobem com a rede pelos pull-ups;
 *   2. PWR a 0 e espera I2C_ARRANQUE_MS pelo arranque do sensor;
 *   3. se algum escravo segurar SDA, até 9 impulsos em SCL e um STOP (UM10204, 3.1.16);
 *   4. inicia o periférico, que põe os pinos na função alternativa (dreno aberto). */
#include <string.h>
#include "placa.h"
#include "app.h"
#include "task.h"

#define I2C_ARRANQUE_MS 20   /* rede a 3,3 V em poucos us; a maioria dos sensores pede <= 15 ms */

typedef struct {
    I2C_HandleTypeDef *h;
    I2C_TypeDef *inst;
    GPIO_TypeDef *pwr_porta, *scl_porta, *sda_porta;
    uint16_t pwr_pino, scl_pino, sda_pino;
} canal_i2c_t;

static const canal_i2c_t CANAIS[2] = {
    { &hi2c1, I2C1, I2C1_PWR_PORTA, I2C1_SCL_PORTA, I2C1_SDA_PORTA,
      I2C1_PWR_PINO, I2C1_SCL_PINO, I2C1_SDA_PINO },
    { &hi2c2, I2C2, I2C2_PWR_PORTA, I2C2_SCL_PORTA, I2C2_SDA_PORTA,
      I2C2_PWR_PINO, I2C2_SCL_PINO, I2C2_SDA_PINO },
};
static volatile uint8_t ligado[2];

/* Espera em ms: antes do escalonador (no arranque) pelo HAL, depois pelo FreeRTOS. */
static void espera_ms(uint32_t ms)
{
    if (xTaskGetSchedulerState() == taskSCHEDULER_NOT_STARTED) HAL_Delay(ms);
    else vTaskDelay(pdMS_TO_TICKS(ms) ? pdMS_TO_TICKS(ms) : 1);
}

/* ~5 us (meio período a 100 kHz), sem depender do tick */
static void meio_periodo(void)
{
    for (volatile uint32_t i = 0; i < SystemCoreClock / 400000U; i++) {}
}

static void pino_modo(GPIO_TypeDef *porta, uint16_t pino, uint32_t modo)
{
    GPIO_InitTypeDef g = {0};
    g.Pin = pino; g.Mode = modo; g.Pull = GPIO_NOPULL; g.Speed = GPIO_SPEED_FREQ_LOW;
    HAL_GPIO_Init(porta, &g);
}

/* Standard mode (RF01), núcleo a 240 MHz (PCLK1). Valores dos campos do TIMINGR e tempos
 * (RM0481): PRESC = 15 -> tPRESC = 16 / 240 MHz = 66,7 ns; SCLL = SCLH = 74 -> tLOW =
 * tHIGH = 75 x 66,7 ns = 5,0 us; SDADEL = 3 -> 200 ns; SCLDEL = 7 -> 8 x 66,7 = 533 ns.
 * Período >= 10 us, ou seja <= 100 kHz (a subida e a sincronização só o alongam), dentro
 * da UM10204: tLOW >= 4,7 us, tHIGH >= 4,0 us, tSU;DAT >= 250 ns. */
#define I2C_TIMING  ((15UL << 28) | (7UL << 20) | (3UL << 16) | (74UL << 8) | 74UL)
static int periferico_iniciar(const canal_i2c_t *c)
{
    I2C_HandleTypeDef *h = c->h;
    h->Instance = c->inst;
    h->Init.Timing = I2C_TIMING;
    h->Init.OwnAddress1 = 0;
    h->Init.AddressingMode = I2C_ADDRESSINGMODE_7BIT;
    h->Init.DualAddressMode = I2C_DUALADDRESS_DISABLE;
    h->Init.OwnAddress2 = 0;
    h->Init.OwnAddress2Masks = I2C_OA2_NOMASK;
    h->Init.GeneralCallMode = I2C_GENERALCALL_DISABLE;
    h->Init.NoStretchMode = I2C_NOSTRETCH_DISABLE;
    if (HAL_I2C_Init(h) != HAL_OK) return -1;
    if (HAL_I2CEx_ConfigAnalogFilter(h, I2C_ANALOGFILTER_ENABLE) != HAL_OK) return -1;
    return 0;
}

/* Liberta o barramento se um escravo ficou a segurar SDA (por exemplo a meio de um byte
 * quando o MCU reiniciou): impulsos em SCL até SDA subir, e depois um STOP. Os pinos
 * ficam em dreno aberto; nunca são postos a 1 à força. */
static int barramento_libertar(const canal_i2c_t *c)
{
    pino_modo(c->scl_porta, c->scl_pino, GPIO_MODE_OUTPUT_OD);
    pino_modo(c->sda_porta, c->sda_pino, GPIO_MODE_OUTPUT_OD);
    HAL_GPIO_WritePin(c->sda_porta, c->sda_pino, GPIO_PIN_SET);      /* solto */
    HAL_GPIO_WritePin(c->scl_porta, c->scl_pino, GPIO_PIN_SET);
    meio_periodo();
    for (int i = 0; i < 9 && HAL_GPIO_ReadPin(c->sda_porta, c->sda_pino) == GPIO_PIN_RESET; i++) {
        HAL_GPIO_WritePin(c->scl_porta, c->scl_pino, GPIO_PIN_RESET);
        meio_periodo();
        HAL_GPIO_WritePin(c->scl_porta, c->scl_pino, GPIO_PIN_SET);
        meio_periodo();
    }
    /* STOP: SDA sobe com SCL a 1 */
    HAL_GPIO_WritePin(c->scl_porta, c->scl_pino, GPIO_PIN_RESET);
    meio_periodo();
    HAL_GPIO_WritePin(c->sda_porta, c->sda_pino, GPIO_PIN_RESET);
    meio_periodo();
    HAL_GPIO_WritePin(c->scl_porta, c->scl_pino, GPIO_PIN_SET);
    meio_periodo();
    HAL_GPIO_WritePin(c->sda_porta, c->sda_pino, GPIO_PIN_SET);
    meio_periodo();
    return HAL_GPIO_ReadPin(c->sda_porta, c->sda_pino) == GPIO_PIN_SET &&
           HAL_GPIO_ReadPin(c->scl_porta, c->scl_pino) == GPIO_PIN_SET ? 0 : -1;
}

/* Desliga o sensor do canal: periférico parado, SCL/SDA a 0, alimentação cortada. */
static void i2c_desligar(uint8_t canal)
{
    const canal_i2c_t *c = &CANAIS[canal];
    ligado[canal] = 0;
    if (c->h->Instance) (void)HAL_I2C_DeInit(c->h);
    HAL_GPIO_WritePin(c->scl_porta, c->scl_pino, GPIO_PIN_RESET);   /* nível antes do modo */
    HAL_GPIO_WritePin(c->sda_porta, c->sda_pino, GPIO_PIN_RESET);
    pino_modo(c->scl_porta, c->scl_pino, GPIO_MODE_OUTPUT_OD);       /* SCL primeiro */
    pino_modo(c->sda_porta, c->sda_pino, GPIO_MODE_OUTPUT_OD);
    HAL_GPIO_WritePin(c->pwr_porta, c->pwr_pino, GPIO_PIN_SET);
}

/* Liga o sensor do canal. Devolve 0 se o barramento ficou livre e o periférico arrancou;
 * em caso de erro o sensor fica desligado. */
static int i2c_ligar(uint8_t canal)
{
    const canal_i2c_t *c = &CANAIS[canal];
    if (ligado[canal]) return 0;
    pino_modo(c->scl_porta, c->scl_pino, GPIO_MODE_ANALOG);
    pino_modo(c->sda_porta, c->sda_pino, GPIO_MODE_ANALOG);
    HAL_GPIO_WritePin(c->pwr_porta, c->pwr_pino, GPIO_PIN_RESET);
    espera_ms(I2C_ARRANQUE_MS);
    if (barramento_libertar(c) != 0 || periferico_iniciar(c) != 0) {
        i2c_desligar(canal);
        return -1;
    }
    ligado[canal] = 1;
    return 0;
}

void i2c_bus_iniciar(void)
{
    __HAL_RCC_GPIOA_CLK_ENABLE();          /* PWR */
    __HAL_RCC_GPIOB_CLK_ENABLE();          /* SCL, SDA */
    for (uint8_t canal = 0; canal < 2; canal++) {
        i2c_desligar(canal);            /* estado conhecido: rede a 0 V, linhas a 0 */
        i2c_ligar(canal);               /* por omissão os sensores ficam ligados */
    }
}

int i2c_ligado(uint8_t canal)
{
    return canal < 2 && ligado[canal];
}

int i2c_executar(uint8_t canal, const mensagem_t *m)
{
    I2C_HandleTypeDef *h = canal == 0 ? &hi2c1 : &hi2c2;
    uint16_t end = (uint16_t)((m->c.endereco & 0x7F) << 1);
    mensagem_t r = *m;
    HAL_StatusTypeDef st;
    r.origem_if = IF_I2C;
    r.origem_canal = canal;
    if (canal > 1) return -1;
    if (TIPO(m) == MSG_CONFIG) {                      /* alimentação do sensor */
        int ok = 0;
        if (m->c.comprimento >= 1) {
            if (m->dados[0]) ok = i2c_ligar(canal);
            else i2c_desligar(canal);
        }
        r.c.tipo = ok == 0 ? MSG_CONFIRMACAO : MSG_ERRO;
        r.c.comprimento = 1;
        r.dados[0] = ligado[canal];
        r.c.marca_us = sincronizacao_agora_us();
        encaminhamento_entrada(&r, 0);
        return ok;
    }
    if (!ligado[canal]) {                             /* sensor desligado */
        r.c.tipo = MSG_ERRO;
        r.c.comprimento = 0;
        r.c.marca_us = sincronizacao_agora_us();
        encaminhamento_entrada(&r, 0);
        return -1;
    }
    if (TIPO(m) == MSG_PEDIDO && m->c.comprimento >= 1) {
        uint8_t n = m->dados[0] > MSG_DADOS_MAX ? MSG_DADOS_MAX : m->dados[0];
        uint16_t pre = m->c.comprimento - 1;          /* bytes a escrever antes da leitura */
        if (pre == 1 || pre == 2) {
            /* registo de 8 ou 16 bits: escrita e leitura com início repetido, sem STOP no
             * meio, como pedem muitos sensores */
            uint16_t reg = pre == 1 ? m->dados[1] : (uint16_t)(m->dados[1] << 8 | m->dados[2]);
            st = HAL_I2C_Mem_Read(h, end, reg, pre == 1 ? I2C_MEMADD_SIZE_8BIT : I2C_MEMADD_SIZE_16BIT,
                                  r.dados, n, 20);
        } else {
            st = HAL_OK;
            if (pre > 0) st = HAL_I2C_Master_Transmit(h, end, (uint8_t *)&m->dados[1], pre, 20);
            if (st == HAL_OK) st = HAL_I2C_Master_Receive(h, end, r.dados, n, 20);
        }
        r.c.tipo = st == HAL_OK ? MSG_DADOS : MSG_ERRO;
        r.c.comprimento = st == HAL_OK ? n : 0;
    } else {
        st = HAL_I2C_Master_Transmit(h, end, (uint8_t *)m->dados, m->c.comprimento, 20);
        r.c.tipo = st == HAL_OK ? MSG_CONFIRMACAO : MSG_ERRO;
        r.c.comprimento = 0;
    }
    if (st == HAL_TIMEOUT || st == HAL_BUSY) {
        /* barramento preso (por exemplo um escravo a segurar SDA): reinicia o periférico
         * e liberta o barramento para a operação seguinte não ficar também presa */
        (void)HAL_I2C_DeInit(h);
        if (barramento_libertar(&CANAIS[canal]) != 0 || periferico_iniciar(&CANAIS[canal]) != 0)
            i2c_desligar(canal);
    }
    r.c.marca_us = sincronizacao_agora_us();
    encaminhamento_entrada(&r, 0);                    /* a resposta segue para o PC */
    return st == HAL_OK ? 0 : -1;
}
