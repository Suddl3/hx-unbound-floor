/* Browsing settings: the shared core (browse.h). What waits in each of the three places, its clock, and the checks before
 * anything loads.
 *
 * A place is in one of three states: nothing waits (w.s 0), waiting without a clock (after br_arrive, or in Click mode with
 * Goes Back off), waiting with a clock. Any change of what was loaded when the last move was made drops the wait.
 *
 * The clock is a listener of our own for the firmware's tick (event class 3) that reads the microsecond counter: a tick comes
 * 10 ms after the last one's listeners are done, and what ours asks of the core takes a few more. It is added on the first move that is
 * held, so nothing runs at start-up and nothing runs at all while every setting is Default. Whether it is there is always read
 * from the firmware's list: where the memory outlives a restart, the list doesn't, and what waited then is forgotten. */

struct br_field { u8 word, lsb, mask, max, dflt; };
static const struct br_field br_fields[4] = { F_PRESETS, F_BLOCKS, F_CHAIN, F_BACK };
static const u16 br_delay_ms[] = { DELAY_MS };          /* by the setting's value; 0 Default, 1 Click */
static const u16 br_back_ms[] = { BACK_MS };            /* 0 Never */
#define NOW F(0x10009bccu, u32 (*)(void))()             /* the firmware's microsecond counter (timer 1) */
#define PANEL_LOCKED R8(0x28177adcu)                    /* the event post drops keys and knobs, not ticks: the editor
                                                         * transfers data, an update begins, or the Floor starts */
#define LISTS R32(0x2808c244u)                          /* the listener lists: {first, last}, 8 bytes a class */
#define UI_ADD F(0x2808c1e4u, void (*)(void *, const char *))   /* ui_addListenerNamed(listener, name) */

static struct {
    u32 next, prev;
    void (*fn)(const void *event, void *arg);
    void *arg;
    u8 cls, name[11];
    u32 room;
} br_node;

static struct br_wait {
    const struct br_source *s;                          /* 0: nothing waits */
    u32 item, loaded, context, count;                   /* what waits, and how things stood at the last move */
    u32 due;                                            /* NOW when the time is up */
    u8 clock;                                           /* 0: no clock */
    u8 moved;                                           /* 0: only arrived, which starts no clock */
    u8 pressed;                                         /* the next tick loads it (a preset) */
    u8 set, back;                                       /* the two settings the clock was started with */
} br_waits[BR_PLACES];
static u32 br_loads;                                    /* preset loads, whoever asked */
static u8 br_busy;                                      /* a source's load() runs */
static const struct br_source *br_after;                /* a preset was handed to the firmware's load: what follows is open */
static u32 br_after_item;
#define BR_NO_LOAD 0xffffffffu                          /* br_tick: no preset to load */

static u32 br_setting(u32 n)                            /* a word without the magic, or a value past the last: the default */
{
    const struct br_field *f = &br_fields[n];
    u32 w = R32(RECORDS + RECORD * f->word + VALUE), v = ((w >> f->lsb) & f->mask) ^ f->dflt;
    return w >> PACK_LSB == PACK_WORD >> PACK_LSB && v <= f->max ? v : f->dflt;
}

u32 br_mode(int place)
{
    u32 v = br_setting((u32)place);
    return v < BR_DELAY ? v : BR_DELAY;
}

int br_loading(void) { return br_busy || br_after; }

void br_count_preset_load(void) { __atomic_fetch_add(&br_loads, 1, __ATOMIC_RELAXED); }

/* Nothing waits here any more, and nothing is drawn faded. Always before a source's load() or home(): they may come back
 * into the core through the firmware's notices. */
static void br_forget(int place)
{
    br_waits[place].s = 0;
    if (place == BR_PRESETS) br_marks.preset_faded = 0;
    else if (place == BR_BLOCKS) br_marks.model_faded = br_marks.wheel_faded = 0;
    else br_marks.chain_on = 0;
}

/* What follows a preset load: was it loaded, else the highlight goes back (1). Only from the tick and from calls for the
 * same place: those are listeners, which the firmware runs one at a time, so the load is over. */
static int br_settle(int place)
{
    const struct br_source *s = br_after;
    if (!s || s->place != place) return 0;
    br_after = 0;
    if (!s->shown() || s->load(br_after_item)) return 0;
    s->home();
    return 1;
}

void br_drop(int place, int put_back)
{
    const struct br_source *s;
    br_settle(place);
    s = br_waits[place].s;
    if (!s) return;
    br_forget(place);
    if (put_back) s->home();
}

/* Is our listener in the firmware's list? Read without its lock too (the drawing asks on other tasks), so a walk that meets
 * a listener just taken out (its link is 0 then) starts again. */
static int br_listed(void)
{
    u32 head = LISTS + 8u * 3u;
    for (int again = 0; again < 4; again++) {
        u32 n = R32(head);
        for (u32 k = 0; n && n != head && k < 64; k++, n = R32(n))
            if (n == (u32)&br_node) return 1;
        if (n == head) break;
    }
    return 0;
}

/* The same for the input listeners: if it is not there, whatever waits is from before a restart. */
static int br_alive(void)
{
    if (br_listed()) return 1;
    for (int p = 0; p < BR_PLACES; p++)
        if (br_waits[p].s) br_forget(p);
    br_busy = 0;
    br_after = 0;
    return 0;
}

/* A source's functions can wait for a lock of the firmware's. Should its wait be gone when they return, nothing follows: no load,
 * nothing put back. So whoever looks at a wait reads its source once, hands that on, and br_same looks last whether it still
 * waits. */
static void br_clock(struct br_wait *w, const struct br_source *s)      /* start the clock the settings ask for now */
{
    u32 ms;
    w->set = (u8)br_setting(s->place);
    w->back = (u8)br_setting(3);
    ms = w->set != BR_CLICK ? br_delay_ms[w->set] : s->back ? br_back_ms[w->back] : 0;
    w->clock = w->moved && ms;
    w->due = NOW + ms * 1000u;
}

static const struct br_source *br_source_of(const struct br_wait *w)
{
    return *(const struct br_source *const volatile *)&w->s;
}

/* Does everything still stand as it did at the last move of s, and does it still wait? */
static int br_same(const struct br_wait *w, const struct br_source *s)
{
    return w->count == *(volatile u32 *)&br_loads && br_mode(s->place) != BR_AS_NOW && w->loaded == s->loaded()
        && w->context == s->context() && br_source_of(w) == s;
}

/* Load what waits for s, if nothing has changed; else, or where it can't be loaded, the highlight goes back. A preset is only
 * answered, for the tick to load; else BR_NO_LOAD. */
static u32 br_go(const struct br_source *s)
{
    int place = s->place, done;
    struct br_wait *w = &br_waits[place];
    u32 item;
    if (!br_same(w, s)) {
        br_drop(place, 1);
        return BR_NO_LOAD;
    }
    item = w->item;
    br_forget(place);
    if (s->preset) {
        br_after = s;
        br_after_item = item;
        return item;
    }
    br_busy = 1;
    done = s->load(item);
    br_busy = 0;
    if (!done) s->home();
    return BR_NO_LOAD;
}

/* -> the preset to load now, or BR_NO_LOAD */
__attribute__((used)) static u32 br_tick(void)
{
    if (br_busy) return BR_NO_LOAD;
    for (int p = 0; p < BR_PLACES; p++) br_settle(p);
    for (int p = 0; p < BR_PLACES; p++) {
        struct br_wait *w = &br_waits[p];
        const struct br_source *s = br_source_of(w);
        if (!s) continue;
        if (!s->shown() || PANEL_LOCKED || !br_same(w, s)) {  /* (locked: the player couldn't call a load off) */
            br_drop(p, 1);
            continue;
        }
        if (w->pressed) return br_go(s);
        if (w->set != br_setting((u32)p) || w->back != br_setting(3)) br_clock(w, s);
        if (!w->clock || (int)(NOW - w->due) < 0) continue;
        w->clock = 0;
        if (w->set != BR_CLICK && (!s->pause_ok || s->pause_ok(w->item))) {
            u32 item = br_go(s);
            if (item != BR_NO_LOAD) return item;
        } else br_drop(p, 1);
    }
    return BR_NO_LOAD;
}

/* The listener: with everything popped it goes on into the firmware's preset load (setlist, preset), which returns to the
 * event post, as from the home screen's own tick. */
__attribute__((naked)) static void br_ticked(void)
{
    __asm__("push {r3, lr}\n bl br_tick\n pop.w {r3, lr}\n adds r1, r0, #1\n it eq\n bxeq lr\n"
            " uxtb r1, r0\n lsrs r0, r0, #8\n ldr.w pc, 1f\n .p2align 2\n1: .word 0x28104485\n");
}

static void br_listen(void)
{
    static const char name[] = "browse";
    if (br_alive()) return;
    br_node.fn = F((u32)br_ticked, void (*)(const void *, void *));
    br_node.arg = 0;
    br_node.cls = 3;
    UI_ADD(&br_node, name);
}

static int br_at(const struct br_source *s, u32 item, int moved)
{
    int place = s->place;
    struct br_wait *w = &br_waits[place];
    const struct br_source *was;
    br_alive();
    if (br_settle(place)) return 1;                     /* the preset it moved on from was not loaded */
    /* the joystick moves the chain's highlight and the model: the newest wins */
    if (place == BR_BLOCKS) br_drop(BR_CHAIN, 1);
    if (place == BR_CHAIN) br_drop(BR_BLOCKS, 1);
    if (br_mode(place) == BR_AS_NOW) {
        br_forget(place);
        return 0;
    }
    br_listen();
    was = br_source_of(w);
    if (was && was != s) br_drop(place, was->shown());
    else if (was && !br_same(w, s)) {                    /* the place it moved on from is gone */
        br_drop(place, 1);
        return 1;
    }
    br_forget(place);
    w->count = *(volatile u32 *)&br_loads;
    w->loaded = s->loaded();
    if (item == w->loaded) return 1;
    w->context = s->context();
    w->item = item;
    w->moved = (u8)moved;
    w->pressed = 0;
    w->s = s;
    br_clock(w, s);
    return 1;
}

int br_move(const struct br_source *s, u32 item) { return br_at(s, item, 1); }

int br_arrive(const struct br_source *s, u32 item) { return br_at(s, item, 0); }

int br_press(const struct br_source *s)
{
    if (!br_alive()) return 0;
    if (br_settle(s->place)) return 1;
    if (br_source_of(&br_waits[s->place]) != s) return 0;
    if (!s->shown()) {
        br_drop(s->place, 1);
        return 0;
    }
    if (s->preset) br_waits[s->place].pressed = 1;
    else br_go(s);
    return 1;
}

const struct br_source *br_waiting(int place, u32 *item)
{
    const struct br_wait *w = &br_waits[place];
    const struct br_source *s = br_source_of(w);
    if (!s || !br_listed()) return 0;
    if (item) *item = w->item;
    return s;
}
