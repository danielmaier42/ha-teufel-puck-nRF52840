// Use the pinned bridge's board and Gazell profile without vendoring it.
#define main usb_bridge_main
#include "main.c"
#undef main

uint8_t send_action(uint8_t action)
{
    uint8_t payload[APP_PAYLOAD_LENGTH] = {0, 0, 0x64};
    switch (action) {
    case 0x61: payload[0] = 0x0a; payload[1] = 1; break;
    case 0x62: payload[0] = 0x0b; payload[1] = 1; break;
    case 0x63: payload[0] = 0x06; break; // Center press (wake or mute).
    case 0x64: payload[0] = 0x04; break; // Center hold (standby candidate).
    default: return 0x58;
    }
    if (!radio_init()) return 0x54;
    if (gzp_crypt_data_send(payload, sizeof(payload))) return 0x59;
    bool link_ack = false;
    nrf_gzll_device_tx_info_t info = {0};
    teufel_gzp_get_last_tx(&link_ack, &info);
    return link_ack ? 0x5a : 0x5b;
}
