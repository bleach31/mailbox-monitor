#include "../include/rtc_codec.h"
#include <cassert>
int main(){
    using namespace mailbox;
    uint8_t r[]={0x59,0x59,0x23,0x31,0x04,0x12,0x26};
    assert(rtc_registers_valid(r));
    for(unsigned n=0;n<=99;n++) assert(bcd_valid(bcd_encode(n))&&bcd_decode(bcd_encode(n))==n);
    r[1]=0x1a; // previously decoded as minute 20, which passed range checks
    assert(!rtc_registers_valid(r));
    r[1]=0x59;r[0]=0xd9;assert(!rtc_registers_valid(r));
    r[0]=0x59;r[5]=0x92;assert(!rtc_registers_valid(r));
    r[5]=0x12;r[4]=7;assert(!rtc_registers_valid(r));
    r[4]=4;r[2]=0x24;assert(!rtc_registers_valid(r));
    r[2]=0x23;r[6]=0x23;assert(!rtc_registers_valid(r));
}
