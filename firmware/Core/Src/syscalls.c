/* Chamadas de sistema mínimas para a newlib (sem sistema de ficheiros). A saída padrão
 * vai para a consola, que só existe na NUCLEO. */
#include <errno.h>
#include <sys/stat.h>
#include "placa.h"

int _write(int fd, char *p, int n)
{
    (void)fd;
#if defined(PLACA_NUCLEO)
    (void)HAL_UART_Transmit(&huart_consola, (uint8_t *)p, (uint16_t)n, 100);
#else
    (void)p;
#endif
    return n;
}
int _read(int fd, char *p, int n)        { (void)fd; (void)p; (void)n; errno = ENOSYS; return -1; }
int _close(int fd)                       { (void)fd; return -1; }
int _lseek(int fd, int o, int w)         { (void)fd; (void)o; (void)w; return 0; }
int _fstat(int fd, struct stat *st)      { (void)fd; st->st_mode = S_IFCHR; return 0; }
int _isatty(int fd)                      { (void)fd; return 1; }
int _getpid(void)                        { return 1; }
int _kill(int pid, int sig)              { (void)pid; (void)sig; errno = EINVAL; return -1; }
