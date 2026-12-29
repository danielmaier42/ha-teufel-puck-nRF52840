cmake_minimum_required(VERSION 3.20)
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(puck_thread_probe)
set(chip ${ZEPHYR_CONNECTEDHOMEIP_MODULE_DIR})
set(samples ${ZEPHYR_NRF_MODULE_DIR}/samples/matter)
include(${chip}/config/nrfconnect/app/enable-gnu-std.cmake)
include(${chip}/src/app/chip_data_model.cmake)
target_include_directories(app PRIVATE ${samples}/common/src ${samples}/light_bulb/src)
target_sources(app PRIVATE main.cpp
    ${samples}/common/src/app/matter_init.cpp
    ${samples}/common/src/app/matter_event_handler.cpp
    ${samples}/common/src/app/task_executor.cpp)
chip_configure_data_model(app INCLUDE_SERVER BYPASS_IDL
    GEN_DIR ${samples}/light_bulb/src/zap-generated
    ZAP_FILE ${samples}/light_bulb/src/light_bulb.zap)
