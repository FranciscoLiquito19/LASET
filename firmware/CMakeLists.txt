# Firmware do gateway multiprotocolo LASET (STM32H563 + FreeRTOS + LwIP).
#
#   cmake -B build -DPLACA=NUCLEO -DCMAKE_TOOLCHAIN_FILE=cmake/gcc-arm-none-eabi.cmake
#   cmake --build build
#
# PLACA=NUCLEO  -> NUCLEO-H563ZI (HSE de 8 MHz do ST-LINK, consola no USART3/VCP)
# PLACA=LASET   -> PCB do projeto v2 (STM32H563VIT6, cristal de 25 MHz)
# As bibliotecas da ST, o FreeRTOS e o LwIP são descarregadas na configuração (FetchContent),
# nas versões fixadas abaixo.
cmake_minimum_required(VERSION 3.22)
project(laset_gateway C ASM)

set(PLACA "NUCLEO" CACHE STRING "NUCLEO ou LASET")
set_property(CACHE PLACA PROPERTY STRINGS NUCLEO LASET)
# Na NUCLEO não há transceivers CAN: os dois FDCAN ficam em loopback interno, o que
# permite ensaiar o encaminhamento de ponta a ponta sem hardware extra.
if(PLACA STREQUAL "NUCLEO")
  option(CAN_LOOPBACK "FDCAN em loopback interno" ON)
  set(HSE 8000000)
elseif(PLACA STREQUAL "LASET")
  option(CAN_LOOPBACK "FDCAN em loopback interno" OFF)
  set(HSE 25000000)
else()
  message(FATAL_ERROR "PLACA tem de ser NUCLEO ou LASET")
endif()

include(FetchContent)
set(FETCHCONTENT_QUIET OFF)
FetchContent_Declare(hal_h5   GIT_REPOSITORY https://github.com/STMicroelectronics/stm32h5xx-hal-driver.git GIT_TAG v1.7.0  GIT_SHALLOW TRUE)
FetchContent_Declare(cmsis_h5 GIT_REPOSITORY https://github.com/STMicroelectronics/cmsis-device-h5.git     GIT_TAG v1.7.0  GIT_SHALLOW TRUE)
FetchContent_Declare(cmsis6   GIT_REPOSITORY https://github.com/ARM-software/CMSIS_6.git                  GIT_TAG v6.1.0  GIT_SHALLOW TRUE)
FetchContent_Declare(freertos GIT_REPOSITORY https://github.com/FreeRTOS/FreeRTOS-Kernel.git              GIT_TAG V11.1.0 GIT_SHALLOW TRUE)
FetchContent_Declare(lwip     GIT_REPOSITORY https://github.com/lwip-tcpip/lwip.git                       GIT_TAG STABLE-2_2_0_RELEASE GIT_SHALLOW TRUE)
foreach(dep hal_h5 cmsis_h5 cmsis6 freertos lwip)
  FetchContent_GetProperties(${dep})
  if(NOT ${dep}_POPULATED)
    FetchContent_Populate(${dep})
  endif()
endforeach()

set(HAL_MODULOS cortex dma dma_ex exti eth eth_ex fdcan flash flash_ex gpio i2c i2c_ex icache iwdg
                pwr pwr_ex rcc rcc_ex tim tim_ex uart uart_ex)
set(HAL_SRC ${hal_h5_SOURCE_DIR}/Src/stm32h5xx_hal.c)
foreach(m ${HAL_MODULOS})
  list(APPEND HAL_SRC ${hal_h5_SOURCE_DIR}/Src/stm32h5xx_hal_${m}.c)
endforeach()

# Porto do Cortex-M33 sem TrustZone (todo o firmware corre no lado não seguro)
set(RTOS ${freertos_SOURCE_DIR})
set(RTOS_PORTO ${RTOS}/portable/GCC/ARM_CM33_NTZ/non_secure)
set(RTOS_SRC ${RTOS}/tasks.c ${RTOS}/queue.c ${RTOS}/list.c ${RTOS}/timers.c
             ${RTOS}/event_groups.c ${RTOS}/stream_buffer.c ${RTOS_PORTO}/port.c ${RTOS_PORTO}/portasm.c)

file(GLOB LWIP_SRC ${lwip_SOURCE_DIR}/src/core/*.c ${lwip_SOURCE_DIR}/src/core/ipv4/*.c)
list(APPEND LWIP_SRC ${lwip_SOURCE_DIR}/src/netif/ethernet.c)

file(GLOB APP_SRC CONFIGURE_DEPENDS Core/Src/*.c)
set(STARTUP ${cmsis_h5_SOURCE_DIR}/Source/Templates/gcc/startup_stm32h563xx.s)
set(LINKER ${CMAKE_CURRENT_SOURCE_DIR}/STM32H563_FLASH.ld)

add_executable(laset_gateway ${APP_SRC} ${HAL_SRC} ${RTOS_SRC} ${LWIP_SRC}
  ${cmsis_h5_SOURCE_DIR}/Source/Templates/system_stm32h5xx.c ${STARTUP})
target_include_directories(laset_gateway PRIVATE
  Core/Inc ${hal_h5_SOURCE_DIR}/Inc ${cmsis_h5_SOURCE_DIR}/Include ${cmsis6_SOURCE_DIR}/CMSIS/Core/Include
  ${RTOS}/include ${RTOS_PORTO} ${lwip_SOURCE_DIR}/src/include)
target_compile_definitions(laset_gateway PRIVATE STM32H563xx USE_HAL_DRIVER HSE_VALUE=${HSE}UL PLACA_${PLACA}
  $<$<BOOL:${CAN_LOOPBACK}>:LASET_CAN_LOOPBACK>)
# Avisos como erros no código do projeto; as bibliotecas de terceiros compilam sem avisos
target_compile_options(laset_gateway PRIVATE -O2 -g3 -std=gnu11
  $<$<COMPILE_LANGUAGE:C>:-Wall -Wextra -Wno-unused-parameter -Wshadow -Wdouble-promotion -Werror>)
set_source_files_properties(${HAL_SRC} ${RTOS_SRC} ${LWIP_SRC}
  ${cmsis_h5_SOURCE_DIR}/Source/Templates/system_stm32h5xx.c PROPERTIES COMPILE_OPTIONS "-w")
target_link_options(laset_gateway PRIVATE -T${LINKER}
  -Wl,-Map=laset_gateway.map -Wl,--print-memory-usage -Wl,--no-warn-rwx-segments)
set_target_properties(laset_gateway PROPERTIES SUFFIX ".elf" LINK_DEPENDS ${LINKER})
add_custom_command(TARGET laset_gateway POST_BUILD
  COMMAND ${CMAKE_OBJCOPY} -O ihex laset_gateway.elf laset_gateway.hex
  COMMAND ${CMAKE_OBJCOPY} -O binary laset_gateway.elf laset_gateway.bin
  COMMAND ${CMAKE_SIZE} laset_gateway.elf)
