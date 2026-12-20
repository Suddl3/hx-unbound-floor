/* Browsing settings: one module from its parts (browse.h has the interface; browse.py builds and places it). */
#include "browse.h"
/* BR_WITH_PICKER, BR_WITH_WHEEL, BR_WITH_CHAIN (browse.py gives them): 1 the part is in, 0 it is left out and behaves as
 * now. Presets is always in. A part asks for another's code only under that part's switch. The head's second word is 3,
 * with the parts left out in its second byte: 1 picker, 2 wheel, 4 chain. */
#ifndef BR_WITH_PICKER
#define BR_WITH_PICKER 1
#endif
#ifndef BR_WITH_WHEEL
#define BR_WITH_WHEEL BR_WITH_PICKER        /* (the wheel needs the picker) */
#endif
#ifndef BR_WITH_CHAIN
#define BR_WITH_CHAIN 1
#endif
__attribute__((section(".head"), used)) const u32 br_head[4] =
    { BR_MAGIC, 3u | (!BR_WITH_PICKER | !BR_WITH_WHEEL << 1 | !BR_WITH_CHAIN << 2) << 8, 0, 0 };
__attribute__((section(".marks"), used)) struct br_marks br_marks = { BR_MAGIC, 0, 0, 0, 0, -1, -1, 0, ~0u, { 0 } };
#include "browse_core.c"
#include "browse_draw.c"
#include "browse_meter.c"
#include "browse_presets.c"
#if BR_WITH_PICKER
#include "browse_picker.c"
#endif
#if BR_WITH_WHEEL
#include "browse_wheel.c"
#endif
#if BR_WITH_CHAIN
#include "browse_draw_chain.c"
#include "browse_chain.c"
#endif
__attribute__((section(".tail"), used)) u32 br_tail = BR_MAGIC;     /* the module ends here (browse.py, LD) */
