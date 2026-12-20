/* Browsing settings: the level meter's module, as every part needs to know it: its settings bytes, and the keys it posts.
 *
 * Once Home is let go, and was pressed on the home screen, the module has the whole screen drawn anew by a joystick press and
 * Home of its own (19 and 2, each pressed and let go). They reach whatever screen is up by then: the home screen, or a list
 * or the block picker that was opened while Home was held. They are nobody's press on what waits there. No other module and
 * nothing in the firmware posts a joystick or knob press that isn't the player's. */
#define METER_PAINT R32(0x2809372cu)                    /* the home view's paint as app init registers it: the stock's or the meter's */
#define METER_STOCK_PAINT 0x280d6be9u
#define METER_CFG 1712u                                 /* the settings bytes, from its paint */

/* The address of the settings bytes: +2 Focus View's switch; +3 bit 0: Home is pressed, bit 1: the module posts its own keys.
 * 0: an image without the module. */
static u32 br_meter(void)
{
    u32 paint = METER_PAINT;
    return paint == METER_STOCK_PAINT ? 0 : (paint & ~1u) + METER_CFG;
}

/* The key event that is being handled is the meter module's own. */
__attribute__((unused)) static int br_posted(void)    /* (the tests build the drawing alone) */
{
    u32 cfg = br_meter();
    return cfg && (R8(cfg + 3) & 2);
}
