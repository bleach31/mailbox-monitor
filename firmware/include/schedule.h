#pragma once
#include <stdint.h>
namespace mailbox {
constexpr int hours[] = {8,10,12,14,16,18,20,21};
// Input minutes since local midnight (JST). Return strictly future delta.
constexpr int next_slot_minutes(int minute) {
    for (int hour : hours) if (hour*60 > minute) return hour*60-minute;
    return 24*60-minute+8*60;
}
}
