/* Consola de depuração no USART3 (VCP da NUCLEO, 115200 baud). A PCB não tem consola:
 * lá, consola_printf não faz nada, para não gastar tempo a transmitir para pinos soltos
 * (cada linha a 115200 baud ocupa a tarefa durante milissegundos). */
#include <stdarg.h>
#include <stdio.h>
#include "placa.h"
#include "app.h"
#include "task.h"
#include "semphr.h"

#if defined(PLACA_NUCLEO)
static SemaphoreHandle_t mutex;
static StaticSemaphore_t mutex_mem;

void consola_iniciar(void)
{
    mutex = xSemaphoreCreateMutexStatic(&mutex_mem);
}

void consola_printf(const char *fmt, ...)
{
    static char buf[256];
    int com_rtos = mutex != NULL && xTaskGetSchedulerState() == taskSCHEDULER_RUNNING;
    if (com_rtos) (void)xSemaphoreTake(mutex, portMAX_DELAY);
    va_list ap;
    va_start(ap, fmt);
    int n = vsnprintf(buf, sizeof buf, fmt, ap);
    va_end(ap);
    if (n > (int)sizeof buf - 1) n = sizeof buf - 1;
    if (n > 0) (void)HAL_UART_Transmit(&huart_consola, (uint8_t *)buf, (uint16_t)n, 100);
    if (com_rtos) (void)xSemaphoreGive(mutex);
}
#else
void consola_iniciar(void) {}

void consola_printf(const char *fmt, ...)
{
    (void)fmt;
}
#endif
