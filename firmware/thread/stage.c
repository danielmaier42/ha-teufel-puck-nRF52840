// The MBR starts this image. Matter and Gazell never share an interrupt table.
#include <stdbool.h>
#include <stdint.h>
#include "nrf.h"
#include "nrf_gzll.h"

extern uint8_t send_action(uint8_t action);

static bool start_crystal(void)
{
    if (NRF_CLOCK->HFCLKSTAT & CLOCK_HFCLKSTAT_SRC_Msk) return true;
    NRF_CLOCK->EVENTS_HFCLKSTARTED = 0;
    NRF_CLOCK->TASKS_HFCLKSTART = 1;
    for (unsigned count = 0; !NRF_CLOCK->EVENTS_HFCLKSTARTED; ++count) {
        if (count == 1000000) return false;
    }
    return true;
}

static uint8_t exercise_radio(void)
{
    static uint8_t channels[] = {2, 26, 42, 59, 79};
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
    for (unsigned count = 0; nrf_gzll_is_enabled(); ++count) {
        if (count == 1000000) return 0x56;
    }
    return nrf_gzll_is_enabled() ? 0x57 : 0x52;
}

int main(void)
{
    SCB->VTOR = 0x1000;
    __DSB();
    __ISB();
    const uint32_t request = NRF_POWER->GPREGRET2;
    const bool action = (request >= 0x61 && request <= 0x64) &&
                        NRF_POWER->GPREGRET == (request ^ 0xffu);
    if (action || request == 0x51) {
        // Consume before running so an interrupted test cannot replay.
        NRF_POWER->GPREGRET = 0;
        NRF_POWER->GPREGRET2 = 0x58;
        __enable_irq();
        // The standalone radio stage runs without USB or the Thread clock driver.
        uint8_t result = 0x53;
        if (start_crystal()) {
            result = action ? send_action((uint8_t)request) : exercise_radio();
        }
        NRF_POWER->GPREGRET2 = result;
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
