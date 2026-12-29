// Stand-in for the USB bridge included by the standalone radio dispatcher.
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>

#define APP_PAYLOAD_LENGTH 6
typedef struct { int unused; } nrf_gzll_device_tx_info_t;

static bool init_ok, response, ack;
static int sends;

static bool radio_init(void)
{
    return init_ok;
}

static bool gzp_crypt_data_send(const uint8_t *payload, uint8_t size)
{
    assert(size == 6 && payload[0] == 0x0b && payload[1] == 1 && payload[2] == 0x64);
    sends++;
    return response;
}

static void teufel_gzp_get_last_tx(bool *out, nrf_gzll_device_tx_info_t *info)
{
    (void)info;
    *out = ack;
}
