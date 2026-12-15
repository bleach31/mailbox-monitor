#include "cycle.h"
#include "esp32_ports.h"

void setup(){
    mailbox::Esp32Ports ports;
    ports.initialize();
    mailbox::run_cycle(ports);
}
void loop(){}
