#include "../include/schedule.h"
#include <iostream>
int main(){
    for(int m=0;m<1440;m++)
        std::cout<<mailbox::next_slot_minutes(m)<<" "<<mailbox::scheduled_second(m*60)<<"\n";
}
