#pragma once
#include <ctime>
#include <cstdint>

namespace mailbox {
class Esp32Ports {
public:
    void initialize();
    bool battery_safe();
    void low_battery_shutdown();
    bool manual_wake();
    bool read_clock(time_t&);
    void set_system_clock(time_t);
    bool arm_next(time_t);
    void arm_recovery();
    bool scheduled(time_t);
    bool configured();
    uint32_t monotonic_ms();
    bool start_deadline();
    void stop_deadline();
    bool connect(uint32_t);
    bool synchronize(bool,uint32_t);
    time_t system_clock();
    bool write_clock(time_t);
    void capture_and_upload(time_t,uint32_t,bool);
    void disconnect();
    void sleep();
};
}
