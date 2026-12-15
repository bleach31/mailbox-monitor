#pragma once
#include <ctime>
#include <cstdint>

namespace mailbox {
constexpr uint32_t active_budget_ms=30000;
constexpr int max_attempts=3;
constexpr time_t earliest_valid_epoch=1704067200;
constexpr int battery_cutoff_mv=3400;
constexpr bool battery_safe_mv(int mv){return mv>battery_cutoff_mv;}

// Test cadence is aligned to wall-clock minutes, not one minute after upload.
constexpr time_t next_test_capture(time_t now){return now-now%60+60;}

// Ports contract: power/sleep methods do not return on hardware. The policy
// explicitly returns after each sleep request so host fakes can safely return.
// An absolute wake must be armed before any blocking capture/network work.
template<class Ports>
void run_cycle(Ports& p) {
    if(!p.battery_safe()){p.low_battery_shutdown();return;}
    const bool manual=p.manual_wake();
    time_t now=0;
    const bool valid=p.read_clock(now);
    if(valid){
        p.set_system_clock(now);
        if(!p.arm_next(now)){p.arm_recovery();p.sleep();return;}
        if(!manual && !p.scheduled(now)){p.sleep();return;}
    }else{
        p.arm_recovery();
    }
    if(!p.configured()){p.sleep();return;}
    const uint32_t start=p.monotonic_ms();
    if(!p.start_deadline()){p.sleep();return;}
    bool trusted=valid;
    const bool connected=p.connect(start);
    if(!p.battery_safe()){p.low_battery_shutdown();return;}
    if(connected){
        trusted=p.synchronize(valid,start);
        now=p.system_clock();
        if(trusted && now>=earliest_valid_epoch && (manual || p.scheduled(now))){
            if(!p.battery_safe()){p.low_battery_shutdown();return;}
            p.capture_and_upload(now,start,manual);
        }
    }
    // Deadline remains active through cleanup and RTC programming.
    p.disconnect();
    if(!p.battery_safe()){p.low_battery_shutdown();return;}
    now=p.system_clock();
    if(!(trusted && now>=earliest_valid_epoch && p.write_clock(now) && p.arm_next(now))){
        p.arm_recovery();
    }
    p.stop_deadline();
    p.sleep();
}

constexpr bool retryable_http(int code){
    return code<=0 || code==408 || code==429 || (code>=500 && code<600);
}
constexpr bool within_budget(uint32_t elapsed,uint32_t reserve){
    return reserve<active_budget_ms && elapsed<active_budget_ms-reserve;
}
}
