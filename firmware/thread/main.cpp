#include "app/matter_init.h"
#include <app/ConcreteAttributePath.h>
#include <app-common/zap-generated/ids/Attributes.h>
#include <app-common/zap-generated/ids/Clusters.h>
#include <platform/CHIPDeviceLayer.h>
#include <zephyr/kernel.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/usb/usb_device.h>
#include <zephyr/sys/reboot.h>
#include <hal/nrf_gpio.h>

using namespace chip::app::Clusters;
static K_SEM_DEFINE(probe, 0, 1);
static bool armed;

void MatterPostAttributeChangeCallback(const chip::app::ConcreteAttributePath &path,
                                       uint8_t, uint16_t size, uint8_t *value)
{
    if (path.mEndpointId != 1 || path.mClusterId != OnOff::Id ||
        path.mAttributeId != OnOff::Attributes::OnOff::Id || size != 1 ||
        !chip::DeviceLayer::ConnectivityMgr().IsThreadAttached()) {
        return;
    }
    // Require a separate off transition before each on. Ignore restored state.
    if (*value == 0) {
        armed = true;
    } else if (armed && *value == 1) {
        armed = false;
        k_sem_give(&probe);
    }
}

// This optional USB console never receives credentials or amplifier commands.
static void report(const struct device *uart, const char *line)
{
    while (*line) uart_poll_out(uart, *line++);
}

int main()
{
    for (unsigned pin : {22u, 23u, 24u}) {
        nrf_gpio_pin_set(pin);
        nrf_gpio_cfg_output(pin);
    }
    const auto result = NRF_POWER->GPREGRET2;
    NRF_POWER->GPREGRET2 = 0;
    nrf_gpio_pin_clear(result == 0x52 ? 22 : result >= 0x53 ? 23 : 24);
    const auto *uart = DEVICE_DT_GET(DT_NODELABEL(probe_uart));
    const bool usb = device_is_ready(uart) && usb_enable(nullptr) == 0;
    if (Nrf::Matter::PrepareServer() != CHIP_NO_ERROR ||
        Nrf::Matter::StartServer() != CHIP_NO_ERROR) {
        nrf_gpio_pin_clear(23);
        return 1;
    }
    unsigned char input;
    while (k_sem_take(&probe, K_MSEC(100)) != 0) {
        uint32_t dtr = 0;
        if (!usb || uart_line_ctrl_get(uart, UART_LINE_CTRL_DTR, &dtr) || !dtr) continue;
        if (uart_poll_in(uart, &input)) continue;
        if (input == '?') {
            chip::DeviceLayer::PlatformMgr().LockChipStack();
            const bool attached = chip::DeviceLayer::ConnectivityMgr().IsThreadAttached();
            const bool advertising = chip::DeviceLayer::ConnectivityMgr().IsBLEAdvertisingEnabled();
            chip::DeviceLayer::PlatformMgr().UnlockChipStack();
            report(uart, "matter=started ");
            report(uart, attached ? "thread=attached " : "thread=detached ");
            report(uart, advertising ? "ble=enabled " : "ble=disabled ");
            static const char *const results[] = {
                "passed", "clock-timeout", "init-failed", "tick-timeout",
                "stop-timeout", "still-active", "interrupted"
            };
            report(uart, "gazell=");
            report(uart, result >= 0x52 && result <= 0x58 ? results[result - 0x52] : "untested");
            report(uart, "\r\n");
        } else if (input == 'D') {
            // Makerdiary UF2 reset hint. No flash erasure on unsupported loaders.
            NRF_POWER->GPREGRET = 0x57;
            sys_reboot(SYS_REBOOT_WARM);
        } else if (input == '!') {
            report(uart, "starting local radio probe\r\n");
            break;
        }
    }
    k_sleep(K_MSEC(800));
    NRF_POWER->GPREGRET2 = 0x51;
    sys_reboot(SYS_REBOOT_WARM);
    return 0;
}
