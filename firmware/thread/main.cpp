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

#include <app/InteractionModelEngine.h>
#include <app/server/Server.h>
#include <app/server/AppDelegate.h>
#include <zephyr/net/openthread.h>
#include <zephyr/sys/printk.h>
#include <openthread/link.h>
#include <openthread/udp.h>
#include <openthread/thread.h>
#include <app-common/zap-generated/cluster-objects.h>
#include <atomic>

using namespace chip::app::Clusters;
using Status = chip::Protocols::InteractionModel::Status;
static K_SEM_DEFINE(pending, 0, 1);
static std::atomic<uint8_t> request{0};

static bool queue_once(uint8_t action)
{
    uint8_t idle = 0;
    if (!request.compare_exchange_strong(idle, action)) return false;
    k_sem_give(&pending);
    return true;
}

class VolumeHandler final : public chip::app::CommandHandlerInterface {
public:
    VolumeHandler() : CommandHandlerInterface(chip::MakeOptional<chip::EndpointId>(1), LevelControl::Id) {}

    void InvokeCommand(HandlerContext &ctx) override
    {
        using Step = LevelControl::Commands::Step::DecodableType;
        HandleCommand<Step>(ctx, [](HandlerContext &context, const Step &args) {
            const auto mode = static_cast<uint8_t>(args.stepMode);
            Status status = Status::InvalidCommand;
            if (mode <= 1 && args.stepSize == 1 && !args.transitionTime.IsNull() &&
                chip::DeviceLayer::ConnectivityMgr().IsThreadAttached()) {
                // Private bridge extension. Never map the native speaker mute switch to power.
                const auto transition = args.transitionTime.Value();
                if (transition == 0 || transition == 0x5450) {
                    const uint8_t action = transition == 0 ? 0x61 + mode : 0x63 + mode;
                    status = queue_once(action) ? Status::Success : Status::Busy;
                }
            }
            context.mCommandHandler.AddStatus(context.mRequestPath, status);
        });
        if (!ctx.mCommandHandled) {
            ctx.SetCommandHandled();
            ctx.mCommandHandler.AddStatus(ctx.mRequestPath, Status::UnsupportedCommand);
        }
    }
};

static VolumeHandler volume;

class SetupStatus final : public AppDelegate {
public:
    void OnCommissioningSessionEstablishmentStarted() override { ++attempts; }
    void OnCommissioningSessionStarted() override { ++sessions; }
    void OnCommissioningSessionEstablishmentError(CHIP_ERROR error) override {
        ++failures;
        lastError = error.AsInteger();
    }
    unsigned attempts = 0, sessions = 0, failures = 0, lastError = 0;
};

static SetupStatus setupStatus;

// Observe sizes only while the operator requests USB diagnostics. No packet data is read.
static unsigned received[4];
static bool countMatter(void *, const otMessage *packet, const otMessageInfo *info)
{
    if (info->mSockPort == 5540) {
        const auto size = otMessageGetLength(packet) - otMessageGetOffset(packet);
        ++received[size == 26 ? 0 : size == 96 ? 1 : size == 98 ? 2 : 3];
    }
    return false;
}
static otUdpReceiver observer{nullptr, countMatter, nullptr};
static bool observing;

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
    nrf_gpio_pin_clear((result == 0x52 || result == 0x59) ? 22 : result >= 0x53 ? 23 : 24);
    // Distinguish the last one-shot outcome even on a power-only USB supply.
    if (result == 0x53 || result == 0x54) nrf_gpio_pin_clear(22); // Yellow
    if (result == 0x5b) nrf_gpio_pin_clear(24); // Magenta
    const auto *uart = DEVICE_DT_GET(DT_NODELABEL(probe_uart));
    const bool usb = device_is_ready(uart) && usb_enable(nullptr) == 0;
    if (Nrf::Matter::PrepareServer() != CHIP_NO_ERROR ||
        Nrf::Matter::StartServer() != CHIP_NO_ERROR) {
        nrf_gpio_pin_clear(23);
        return 1;
    }
    {
        chip::DeviceLayer::StackLock lock;
        chip::Server::GetInstance().GetCommissioningWindowManager().SetAppDelegate(&setupStatus);
        if (chip::app::InteractionModelEngine::GetInstance()->RegisterCommandHandler(&volume) != CHIP_NO_ERROR) {
            nrf_gpio_pin_clear(23);
            return 1;
        }
    }
    unsigned char input;
    while (k_sem_take(&pending, K_MSEC(100)) != 0) {
        uint32_t dtr = 0;
        if (!usb || uart_line_ctrl_get(uart, UART_LINE_CTRL_DTR, &dtr) || !dtr) continue;
        if (uart_poll_in(uart, &input)) continue;
        if (input == 'M') {
            auto *ctx = openthread_get_default_context();
            openthread_api_mutex_lock(ctx);
            auto *ot = openthread_get_default_instance();
            if (observing) {
                if (otUdpRemoveReceiver(ot, &observer) == OT_ERROR_NONE) observing = false;
            } else {
                for (auto &value : received) value = 0;
                observing = otUdpAddReceiver(ot, &observer) == OT_ERROR_NONE;
            }
            openthread_api_mutex_unlock(ctx);
            report(uart, observing ? "metrics=on\r\n" : "metrics=off\r\n");
        } else if (input == 'S') {
            char line[240];
            unsigned attempts, sessions, failures, error;
            {
                chip::DeviceLayer::StackLock lock;
                attempts = setupStatus.attempts;
                sessions = setupStatus.sessions;
                failures = setupStatus.failures;
                error = setupStatus.lastError;
            }
            auto *ctx = openthread_get_default_context();
            openthread_api_mutex_lock(ctx);
            auto *ot = openthread_get_default_instance();
            char sizes[100];
            snprintk(sizes, sizeof(sizes), " udp26=%u udp96=%u udp98=%u other=%u",
                     received[0], received[1], received[2], received[3]);
            const auto ip = *otThreadGetIp6Counters(ot);
            const auto mac = *otLinkGetCounters(ot);
            int8_t rssi = 127;
            otThreadGetParentAverageRssi(ot, &rssi);
            openthread_api_mutex_unlock(ctx);
            snprintk(line, sizeof(line),
                     "attempts=%u sessions=%u failures=%u error=%u rssi=%d "
                     "tx=%u rx=%u tx_fail=%u rx_fail=%u frames=%u retries=%u busy=%u crc=%u%s\r\n",
                     attempts, sessions, failures, error, rssi, ip.mTxSuccess, ip.mRxSuccess,
                     ip.mTxFailure, ip.mRxFailure, mac.mTxTotal, mac.mTxRetry, mac.mTxErrCca, mac.mRxErrFcs, observing ? sizes : "");
            report(uart, line);
        } else if (input == 'C') {
            // Local USB access only. Never replace another controller's open window.
            const char *response = "window=unavailable\r\n";
            {
                chip::DeviceLayer::StackLock lock;
                auto &window = chip::Server::GetInstance().GetCommissioningWindowManager();
                if (window.IsCommissioningWindowOpen()) {
                    response = "window=busy\r\n";
                } else if (chip::DeviceLayer::ConnectivityMgr().IsThreadAttached() &&
                           window.OpenBasicCommissioningWindow(chip::System::Clock::Seconds32(180),
                               chip::CommissioningWindowAdvertisement::kDnssdOnly) == CHIP_NO_ERROR) {
                    response = "window=opened\r\n";
                }
            }
            report(uart, response);
        } else if (input == '?') {
            chip::DeviceLayer::PlatformMgr().LockChipStack();
            const bool attached = chip::DeviceLayer::ConnectivityMgr().IsThreadAttached();
            const bool advertising = chip::DeviceLayer::ConnectivityMgr().IsBLEAdvertisingEnabled();
            auto &server = chip::Server::GetInstance();
            const auto fabrics = server.GetFabricTable().FabricCount();
            const bool open = server.GetCommissioningWindowManager().IsCommissioningWindowOpen();
            chip::DeviceLayer::PlatformMgr().UnlockChipStack();
            report(uart, "matter=started ");
            report(uart, attached ? "thread=attached " : "thread=detached ");
            report(uart, advertising ? "ble=enabled " : "ble=disabled ");
            static const char *const results[] = {
                "passed", "clock-timeout", "init-failed", "tick-timeout",
                "stop-timeout", "still-active", "interrupted", "step-confirmed", "step-unconfirmed", "no-link-ack"
            };
            report(uart, "gazell=");
            report(uart, result >= 0x52 && result <= 0x5b ? results[result - 0x52] : "untested");
            report(uart, open ? " window=open" : " window=closed");
            report(uart, fabrics == 0 ? " fabrics=0" : fabrics == 1 ? " fabrics=1" : " fabrics=multiple");
            report(uart, "\r\n");
        } else if (input == 'D') {
            // Makerdiary UF2 reset hint. No flash erasure on unsupported loaders.
            NRF_POWER->GPREGRET = 0x57;
            sys_reboot(SYS_REBOOT_WARM);
        } else if (input == '!') {
            report(uart, "starting local radio probe\r\n");
            queue_once(0x51);
        }
    }
    k_sleep(K_MSEC(800));
    const uint8_t action = request.load();
    if (action >= 0x61 && action <= 0x64) NRF_POWER->GPREGRET = action ^ 0xffu;
    NRF_POWER->GPREGRET2 = action;
    sys_reboot(SYS_REBOOT_WARM);
    return 0;
}
