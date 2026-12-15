#include "../include/schedule.h"
#include <cassert>
int main() {
  assert(mailbox::next_slot_minutes(8*60)==120);
  assert(mailbox::next_slot_minutes(20*60)==60);
  assert(mailbox::next_slot_minutes(21*60)==660);
  assert(mailbox::next_slot_minutes(23*60+59)==481);
  assert(mailbox::next_slot_minutes(0)==480);
}
