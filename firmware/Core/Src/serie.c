/* RS232 (ligação ao PC, tramas COBS + CRC-16), RS485 (dados em bruto, sem o eco do que a
 * própria unidade emite) e receção do GPS.
 * A receção usa ReceiveToIdle: cada bloco recebido até a linha ficar livre é tratado
 * de uma vez. */
#include <string.h>
#include "placa.h"
#include "app.h"
#include "trama_pc.h"
#include "task.h"
#include "stream_buffer.h"

#define BLOCO 64
static uint8_t rx232[BLOCO], rx485[BLOCO], rxgps[BLOCO];

/* bytes da ligação série ao PC, consumidos pela tarefa pc_serie */
static StreamBufferHandle_t sb_pc;
static StaticStreamBuffer_t sb_pc_mem;
static uint8_t sb_pc_buf[1024];
/* bytes do GPS, consumidos pela tarefa de sincronização */
StreamBufferHandle_t sb_gps;
static StaticStreamBuffer_t sb_gps_mem;
static uint8_t sb_gps_buf[512];

static volatile uint32_t erros_rx, falhas_rearme;

/* (Re)arma a receção por blocos de um UART. Se falhar, a receção desse UART pára até
 * ao próximo erro ou reinício: conta-se, para aparecer no estado. */
static void receber(UART_HandleTypeDef *h)
{
    uint8_t *b = h == &huart_rs232 ? rx232 : h == &huart_rs485 ? rx485 : h == &huart_gps ? rxgps : NULL;
    if (b == NULL) return;
    if (HAL_UARTEx_ReceiveToIdle_IT(h, b, BLOCO) != HAL_OK) falhas_rearme++;
}

static StaticTask_t pc_tcb;
static StackType_t pc_pilha[768];

static void bloco_para_mensagem(uint8_t interface, const uint8_t *d, uint16_t n, BaseType_t *acordar)
{
    mensagem_t m;
    memset(&m.c, 0, sizeof m.c);
    m.c.versao = MSG_VERSAO;
    m.c.tipo = MSG_DADOS;
    m.c.interface = interface;
    m.c.comprimento = n;
    m.c.marca_us = sincronizacao_agora_us();
    m.origem_if = interface;
    m.origem_canal = 0;
    m.urgente = 0;
    memcpy(m.dados, d, n);
    encaminhamento_entrada_isr(&m, acordar);
}

void HAL_UARTEx_RxEventCallback(UART_HandleTypeDef *h, uint16_t n)
{
    BaseType_t acordar = pdFALSE;
    if (h == &huart_rs232) {
        if (tabela.pc_if == IF_RS232) (void)xStreamBufferSendFromISR(sb_pc, rx232, n, &acordar);
        else bloco_para_mensagem(IF_RS232, rx232, n, &acordar);
    } else if (h == &huart_rs485) {
        bloco_para_mensagem(IF_RS485, rx485, n, &acordar);
    } else if (h == &huart_gps) {
        (void)xStreamBufferSendFromISR(sb_gps, rxgps, n, &acordar);
    }
    receber(h);
    portYIELD_FROM_ISR(acordar);
}

void HAL_UART_ErrorCallback(UART_HandleTypeDef *h)
{
    /* Erro de trama, ruído ou sobreposição. Nos erros que não bloqueiam (paridade, trama,
     * ruído) a HAL do H5 continua a receber; só se rearma se a receção parou mesmo. */
    erros_rx++;
    if (h->RxState == HAL_UART_STATE_READY) receber(h);
}

/* Tramas vindas do PC: COBS(cabeçalho + dados + CRC-16 LE), 0x00 no fim. */
static void tarefa_pc_serie(void *arg)
{
    (void)arg;
    static pc_fluxo_t f;
    mensagem_t m;
    uint8_t b;
    for (;;) {
        if (xStreamBufferReceive(sb_pc, &b, 1, portMAX_DELAY) != 1) continue;
        if (!pc_fluxo_byte(&f, b, &m)) continue;
        m.origem_if = IF_RS232;
        m.origem_canal = 0;
        m.urgente = (m.c.tipo & TIPO_URGENTE) != 0;
        encaminhamento_entrada(&m, pdMS_TO_TICKS(10));
    }
}

int pc_serie_enviar(const mensagem_t *m)
{
    static uint8_t t[PC_TRAMA_MAX];
    size_t k = pc_para_trama(m, t);
    return HAL_UART_Transmit(&huart_rs232, t, (uint16_t)k, 50) == HAL_OK ? 0 : -1;
}

int rs232_enviar_bruto(const mensagem_t *m)
{
    return HAL_UART_Transmit(&huart_rs232, (uint8_t *)m->dados, m->c.comprimento, 50) == HAL_OK ? 0 : -1;
}

int rs485_enviar(const mensagem_t *m)
{
    /* O USART2 ativa o DE durante a transmissão. O recetor do ADM2582E está sempre
     * ligado (~RE a GND), por isso a unidade recebe o próprio eco: pára-se a receção
     * enquanto emite e deita-se fora o que entrou, para o eco não seguir para o
     * encaminhamento como se fosse dado recebido. */
    (void)HAL_UART_AbortReceive(&huart_rs485);
    int r = HAL_UART_Transmit(&huart_rs485, (uint8_t *)m->dados, m->c.comprimento, 50) == HAL_OK ? 0 : -1;
    __HAL_UART_SEND_REQ(&huart_rs485, UART_RXDATA_FLUSH_REQUEST);
    __HAL_UART_CLEAR_FLAG(&huart_rs485, UART_CLEAR_OREF | UART_CLEAR_IDLEF | UART_CLEAR_FEF | UART_CLEAR_NEF);
    receber(&huart_rs485);
    return r;
}

void serie_iniciar(void)
{
    sb_pc = xStreamBufferCreateStatic(sizeof sb_pc_buf, 1, sb_pc_buf, &sb_pc_mem);
    sb_gps = xStreamBufferCreateStatic(sizeof sb_gps_buf, 1, sb_gps_buf, &sb_gps_mem);
    xTaskCreateStatic(tarefa_pc_serie, "pc_serie", sizeof pc_pilha / sizeof pc_pilha[0], NULL, 4,
                      pc_pilha, &pc_tcb);
    receber(&huart_rs232);
    receber(&huart_rs485);
    receber(&huart_gps);
}

void serie_estado(void)
{
    if (erros_rx || falhas_rearme)
        consola_printf("  Série: %lu erros de receção, %lu falhas a rearmar a receção\r\n",
                       (unsigned long)erros_rx, (unsigned long)falhas_rearme);
}
