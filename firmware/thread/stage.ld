MEMORY
{
    FLASH (rx) : ORIGIN = 0x1000, LENGTH = 0x7000
    RAM (rwx) : ORIGIN = 0x20000008, LENGTH = 0x3fff8
}
INCLUDE "nrf_common.ld"
