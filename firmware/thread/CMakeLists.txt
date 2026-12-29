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

# Use the speaker device type for the Level Control endpoint. Leave the SDK intact.
set(model "${samples}/light_bulb/src/zap-generated/endpoint_config.h")
file(READ "${model}" header)
string(FIND "${header}" "0x00000101, 2" light_index)
if(light_index EQUAL -1)
    message(FATAL_ERROR "Unexpected Matter device model. Use NCS v2.6.2.")
endif()
string(REPLACE "0x00000101, 2" "0x00000022, 1" header "${header}")
file(MAKE_DIRECTORY "${CMAKE_CURRENT_BINARY_DIR}/speaker/zap-generated")
file(WRITE "${CMAKE_CURRENT_BINARY_DIR}/speaker/zap-generated/endpoint_config.h" "${header}")
target_include_directories(app BEFORE PRIVATE "${CMAKE_CURRENT_BINARY_DIR}/speaker")
