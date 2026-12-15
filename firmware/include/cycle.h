#pragma once
#include <ctime>
#include <cstdint>

namespace mailbox {
constexpr uint32_t active_budget_ms=30000;
constexpr int max_attempts=3;
constexpr time_t earliest_valid_epoch=1704067200;

// Ports contract: power/sleep methods do not return on hardware. The policy
// explicitly returns after each sleep request so host fakes can safely return.
// An absolute wake must be armed before any blocking capture/network work.
template<class Ports>
void run_cycle(Ports& p) {
    time_t now=0;
    const bool valid=p.read_clock(now);
    if(valid){
        p.set_system_clock(now);
        if(!p.arm_next(now)){p.arm_recovery();p.sleep();return;}
        if(!p.scheduled(now)){p.sleep();return;}
    }else{
        p.arm_recovery();
    }
    if(!p.configured()){p.sleep();return;}
    const uint32_t start=p.monotonic_ms();
    if(!p.start_deadline()){p.sleep();return;}
    if(p.connect(start)){
        p.synchronize(valid,start);
        now=p.system_clock();
        if(now>=earliest_valid_epoch && p.scheduled(now)){
            p.capture_and_upload(now,start);
        }
    }
    p.stop_deadline();
    p.disconnect();
    now=p.system_clock();
    if(now>=earliest_valid_epoch && p.write_clock(now) && p.arm_next(now)){
        p.sleep();return;
    }
    p.arm_recovery();
    p.sleep();
}

constexpr bool retryable_http(int code){
    return code<=0 || code==408 || code==429 || (code>=500 && code<600);
}
constexpr bool within_budget(uint32_t elapsed,uint32_t reserve){
    return reserve<active_budget_ms && elapsed<active_budget_ms-reserve;
}
}
