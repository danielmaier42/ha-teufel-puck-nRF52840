// Use the pinned bridge's board and Gazell profile without vendoring it.
#define main usb_bridge_main
#include "main.c"
#undef main

bool send_action(uint8_t action)
{
    uint8_t payload[APP_PAYLOAD_LENGTH] = {0, 0, 0x64};
    switch (action) {
    case 0x61: payload[0] = 0x0a; payload[1] = 1; break;
    case 0x62: payload[0] = 0x0b; payload[1] = 1; break;
    case 0x63: payload[0] = 0x06; break; // Center press (wake or mute).
    case 0x64: payload[0] = 0x04; break; // Center hold (standby candidate).
    default: return false;
    }
    return radio_init() && gzp_crypt_data_send(payload, sizeof(payload));
}
