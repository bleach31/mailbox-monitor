#pragma once
#include <cstdint>
namespace mailbox {
constexpr bool bcd_valid(uint8_t b) {
    return (b>>4)<=9 && (b&15)<=9;
}
constexpr uint8_t bcd_encode(unsigned n) {
    return static_cast<uint8_t>((n/10)*16+n%10);
}
constexpr unsigned bcd_decode(uint8_t b) {
    return (b>>4)*10+(b&15);
}
// BM8563 UTC time registers 02h..08h: reject voltage-low, reserved bits,
// malformed BCD, invalid weekday and unsupported century before conversion.
constexpr bool rtc_registers_valid(const uint8_t (&r)[7]){
    return !(r[0]&0x80) && !(r[1]&0x80) && !(r[2]&0xc0) &&
           !(r[3]&0xc0) && r[4]<=6 && !(r[5]&0xe0) &&
           bcd_valid(r[0]) && bcd_valid(r[1]) && bcd_valid(r[2]) &&
           bcd_valid(r[3]) && bcd_valid(r[5]) && bcd_valid(r[6]) &&
           bcd_decode(r[0])<=59 && bcd_decode(r[1])<=59 && bcd_decode(r[2])<=23 &&
           bcd_decode(r[3])>=1 && bcd_decode(r[3])<=31 &&
           bcd_decode(r[5])>=1 && bcd_decode(r[5])<=12 &&
           bcd_decode(r[6])>=24;
}
}
