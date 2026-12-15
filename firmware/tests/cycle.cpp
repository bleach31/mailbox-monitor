#include "../include/cycle.h"
#include <cassert>
#include <string>
#include <vector>
#include <algorithm>

struct Fake {
    bool rtc=true, arm=true, slot=true, config=true, deadline=true, network=true, clock_write=true, sync=true;
    bool manual=false;
    time_t now=1800000000;
    bool manual_wake(){return manual;}
    std::vector<std::string> calls;
    bool read_clock(time_t& t){calls.push_back("read");t=now;return rtc;}
    void set_system_clock(time_t){calls.push_back("set");}
    bool arm_next(time_t){calls.push_back("arm");return arm;}
    void arm_recovery(){calls.push_back("recover");}
    bool scheduled(time_t){calls.push_back("slot");return slot;}
    bool configured(){calls.push_back("config");return config;}
    uint32_t monotonic_ms(){return 1;}
    bool start_deadline(){calls.push_back("deadline");return deadline;}
    bool connect(uint32_t){calls.push_back("connect");return network;}
    bool synchronize(bool valid,uint32_t){calls.push_back("sync");return sync||valid;}
    time_t system_clock(){return now;}
    bool write_clock(time_t){calls.push_back("write");return clock_write;}
    void capture_and_upload(time_t,uint32_t,bool is_manual){calls.push_back(is_manual?"manual":"capture");}
    void stop_deadline(){calls.push_back("stop");}
    void disconnect(){calls.push_back("disconnect");}
    void sleep(){calls.push_back("sleep");}
    bool has(const char* n){return std::find(calls.begin(),calls.end(),n)!=calls.end();}
};
int main(){
  using namespace mailbox;
  Fake a; run_cycle(a);
  assert((a.calls==std::vector<std::string>{"read","set","arm","slot","config","deadline","connect","sync","slot","capture","disconnect","write","arm","stop","sleep"}));
  Fake b;b.slot=false;run_cycle(b);assert(!b.has("connect")&&!b.has("capture")&&b.calls.back()=="sleep");
  Fake c;c.arm=false;run_cycle(c);assert(c.has("recover")&&!c.has("connect")&&c.calls.back()=="sleep");
  Fake d;d.network=false;run_cycle(d);assert(!d.has("capture")&&d.has("stop")&&d.calls.back()=="sleep");
  Fake e;e.rtc=false;e.now=0;run_cycle(e);assert(e.has("recover")&&!e.has("capture")&&e.calls.back()=="sleep");
  Fake f;f.deadline=false;run_cycle(f);assert(!f.has("connect")&&f.calls.back()=="sleep");
  Fake g;g.clock_write=false;run_cycle(g);assert(g.has("recover")&&g.calls.back()=="sleep");
  Fake h;h.config=false;run_cycle(h);assert(!h.has("deadline")&&h.calls.back()=="sleep");
  Fake i;i.rtc=false;i.sync=false;run_cycle(i);
  assert(!i.has("capture")&&!i.has("write")&&i.has("recover"));
  Fake j;j.rtc=false;j.network=false;run_cycle(j);
  assert(!j.has("write")&&!j.has("capture"));
  Fake k;k.rtc=false;run_cycle(k);assert(k.has("capture")&&k.has("write"));
  Fake m;m.manual=true;m.slot=false;run_cycle(m);assert(m.has("manual")&&!m.has("capture")&&m.has("arm")&&m.calls.back()=="sleep");
  Fake n;n.manual=true;n.rtc=false;n.sync=false;run_cycle(n);assert(!n.has("manual")&&n.has("recover"));
  Fake o;o.manual=true;o.slot=true;run_cycle(o);assert(o.has("manual")&&!o.has("capture"));
  static_assert(next_test_capture(1800000000)==1800000060);
  static_assert(next_test_capture(1800000059)==1800000060);
  static_assert(next_test_capture(1800000060)==1800000120);
  assert(retryable_http(-1)&&retryable_http(408)&&retryable_http(429)&&retryable_http(503));
  assert(!retryable_http(200)&&!retryable_http(301)&&!retryable_http(401)&&!retryable_http(409));
  assert(within_budget(28999,1000)&&!within_budget(29000,1000)&&!within_budget(0,30000));
}
