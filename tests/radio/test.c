#include "../../firmware/thread/radio.c"

int main(void)
{
    assert(send_action(0x60) == 0x58 && sends == 0);
    assert(send_action(0x62) == 0x54 && sends == 0);
    init_ok = true;
    assert(send_action(0x62) == 0x5b && sends == 1);
    ack = true;
    assert(send_action(0x62) == 0x5a && sends == 2);
    response = true;
    assert(send_action(0x62) == 0x59 && sends == 3);
}
