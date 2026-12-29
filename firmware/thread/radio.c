// Use the pinned bridge's board and Gazell profile without vendoring it.
#define main usb_bridge_main
#include "main.c"
#undef main

bool send_step(bool up)
{
    if (!radio_init()) return false;
    const uint8_t step[APP_PAYLOAD_LENGTH] = {up ? 0x0a : 0x0b, 1, 0x64};
    return gzp_crypt_data_send(step, sizeof(step));
}
