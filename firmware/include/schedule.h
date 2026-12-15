#pragma once
#include <stdint.h>
namespace mailbox {
constexpr int hours[] = {8,10,12,14,16,18,20,21};
constexpr int grace_seconds=300;
constexpr bool scheduled_second(int second_of_day){
    if(second_of_day<0 || second_of_day>=86400) return false;
    for(int hour:hours) if(second_of_day>=hour*3600 && second_of_day<hour*3600+grace_seconds) return true;
    return false;
}
// Input minutes since local midnight (JST). Return strictly future delta.
constexpr int next_slot_minutes(int minute) {
    for (int hour : hours) if (hour*60 > minute) return hour*60-minute;
    return 24*60-minute+8*60;
}
}
