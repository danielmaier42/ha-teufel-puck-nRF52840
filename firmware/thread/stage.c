// The MBR starts this image. Matter and Gazell never share an interrupt table.
#include <stdbool.h>
#include <stdint.h>
#include "nrf.h"
#include "nrf_gzll.h"

static volatile bool stopped;
void nrf_gzll_disabled(void) { stopped = true; }
void nrf_gzll_device_tx_success(uint32_t pipe, nrf_gzll_device_tx_info_t info) {}
void nrf_gzll_device_tx_failed(uint32_t pipe, nrf_gzll_device_tx_info_t info) {}
void nrf_gzll_host_rx_data_ready(uint32_t pipe, nrf_gzll_host_rx_info_t info) {}

static uint8_t exercise_radio(void)
{
    static uint8_t channels[] = {2, 26, 42, 59, 79};
    NRF_CLOCK->EVENTS_HFCLKSTARTED = 0;
    NRF_CLOCK->TASKS_HFCLKSTART = 1;
    for (unsigned count = 0; !NRF_CLOCK->EVENTS_HFCLKSTARTED; ++count) {
        if (count == 1000000) return 0x53;
    }
    // An idle, unsynchronized Device has no heartbeat. Only the Host
    // provides timeslot ticks without queuing a transmit payload.
    if (!nrf_gzll_init(NRF_GZLL_MODE_HOST) ||
        !nrf_gzll_set_xosc_ctl(NRF_GZLL_XOSC_CTL_MANUAL) ||
        !nrf_gzll_set_rx_pipes_enabled(0) ||
        !nrf_gzll_set_datarate(NRF_GZLL_DATARATE_2MBIT) ||
        !nrf_gzll_set_timeslot_period(504) ||
        !nrf_gzll_set_channel_table(channels, sizeof(channels)) ||
        !nrf_gzll_enable()) return 0x54;
    // No payload is queued. Exercise the timer, IRQ and shutdown paths only.
    for (unsigned count = 0; nrf_gzll_get_tick_count() < 4; ++count) {
        if (count == 1000000) return 0x55;
    }
    nrf_gzll_disable();
    for (unsigned count = 0; !stopped; ++count) {
        if (count == 1000000) return 0x56;
    }
    return nrf_gzll_is_enabled() ? 0x57 : 0x52;
}

int main(void)
{
    SCB->VTOR = 0x1000;
    __DSB();
    __ISB();
    if (NRF_POWER->GPREGRET2 == 0x51) {
        // Consume before running so an interrupted test cannot replay.
        NRF_POWER->GPREGRET2 = 0x58;
        __enable_irq();
        NRF_POWER->GPREGRET2 = exercise_radio();
        NVIC_SystemReset();
    }
    const uint32_t *vectors = (const uint32_t *)0x8000;
    uint32_t sp = vectors[0], pc = vectors[1];
    if (sp < 0x20000008 || sp > 0x20040000 || (sp & 7) ||
        pc < 0x8001 || pc >= 0xe0000 || !(pc & 1)) {
        for (;;) __WFE();
    }
    __disable_irq();
    SCB->VTOR = (uint32_t)vectors;
    __DSB();
    __ISB();
    __asm volatile("msr msp, %0\n cpsie i\n bx %1" :: "r"(sp), "r"(pc) : "memory");
    __builtin_unreachable();
}
