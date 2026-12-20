/* Linker script para o STM32H563 (VIT6 na PCB, ZIT6 na NUCLEO): 2 MB de flash em dois
 * bancos de 1 MB (setores de 8 KB) e 640 KB de SRAM (SRAM1, SRAM2 e SRAM3 contíguas).
 * O código corre do banco 1. Os dois primeiros setores do banco 2 guardam a
 * configuração persistente (RF18): apagar e escrever no banco 2 não pára o CPU, e
 * reprogramar o firmware não apaga a configuração. No Cortex-M33 não há cache de dados,
 * por isso os descritores e buffers da Ethernet podem ficar em qualquer SRAM.
 */
ENTRY(Reset_Handler)
_estack = ORIGIN(RAM) + LENGTH(RAM);
_Min_Heap_Size = 0x400;
_Min_Stack_Size = 0x1000;     /* pilha principal: arranque e interrupções */
/* Limite da pilha principal no registo MSPLIM (startup): se a pilha passar daqui, o
 * Cortex-M33 gera uma UsageFault em vez de escrever por cima das variáveis. As pilhas
 * das tarefas têm o mesmo limite em hardware (PSPLIM, posto pelo porto do FreeRTOS). */
_sstack = _estack - _Min_Stack_Size;

MEMORY
{
  FLASH  (rx)  : ORIGIN = 0x08000000, LENGTH = 1024K
  CONFIG (r)   : ORIGIN = 0x08100000, LENGTH = 16K      /* setores 0 e 1 do banco 2: cópias A e B (flash_config.c) */
  RAM    (xrw) : ORIGIN = 0x20000000, LENGTH = 640K
}

__config_ini = ORIGIN(CONFIG);
__config_fim = ORIGIN(CONFIG) + LENGTH(CONFIG);

SECTIONS
{
  .isr_vector : { . = ALIGN(4); KEEP(*(.isr_vector)) . = ALIGN(4); } >FLASH
  .text : { . = ALIGN(4); *(.text) *(.text*) *(.glue_7) *(.glue_7t) *(.eh_frame)
            KEEP (*(.init)) KEEP (*(.fini)) . = ALIGN(4); _etext = .; } >FLASH
  .rodata : { . = ALIGN(4); *(.rodata) *(.rodata*) . = ALIGN(4); } >FLASH
  .ARM.extab : { *(.ARM.extab* .gnu.linkonce.armextab.*) } >FLASH
  .ARM : { __exidx_start = .; *(.ARM.exidx*) __exidx_end = .; } >FLASH
  .preinit_array : { PROVIDE_HIDDEN (__preinit_array_start = .); KEEP (*(.preinit_array*)) PROVIDE_HIDDEN (__preinit_array_end = .); } >FLASH
  .init_array : { PROVIDE_HIDDEN (__init_array_start = .); KEEP (*(SORT(.init_array.*))) KEEP (*(.init_array*)) PROVIDE_HIDDEN (__init_array_end = .); } >FLASH
  .fini_array : { PROVIDE_HIDDEN (__fini_array_start = .); KEEP (*(SORT(.fini_array.*))) KEEP (*(.fini_array*)) PROVIDE_HIDDEN (__fini_array_end = .); } >FLASH

  _sidata = LOADADDR(.data);
  .data : { . = ALIGN(4); _sdata = .; *(.data) *(.data*) . = ALIGN(4); _edata = .; } >RAM AT> FLASH

  .bss : { . = ALIGN(4); _sbss = .; __bss_start__ = _sbss; *(.bss) *(.bss*) *(COMMON)
           . = ALIGN(4); _ebss = .; __bss_end__ = _ebss; } >RAM

  ASSERT(_ebss + _Min_Heap_Size <= _sstack, "RAM insuficiente para dados, heap e pilha principal")

  ._user_heap_stack : { . = ALIGN(8); PROVIDE ( end = . ); PROVIDE ( _end = . );
           . = . + _Min_Heap_Size; . = . + _Min_Stack_Size; . = ALIGN(8); } >RAM


  .ARM.attributes 0 : { *(.ARM.attributes) }
}
