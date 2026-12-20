/* Browsing settings: presets (browse.h). Two screens: the preset knob on the home screen, and the preset list.
 *
 * The firmware's cursors keep moving as they do (home +0x19a0; list +0x58 the setlist, +0x59 the preset); a move normally
 * starts the firmware's own countdown (home +0x19a1, list +0x6d) whose end loads the preset. While Presets isn't Default
 * the move goes to the core instead and the countdown stays 0, so neither screen's tick ever loads anything. The
 * countdowns are also read for something else: home's for the title's grey (br_home_pending answers instead), the list's
 * for the row Move Preset takes, which does nothing while a preset waits (br_move_preset).
 *
 * The item is setlist << 8 | preset. */

#define HOME 0x2818c21cu                                /* the home view: +0 it is shown */
#define LIST 0x2818ad84u                                /* the list view: +0x6c the column (0 setlists, 1 presets, 2 and 3
                                                         * presets while a snapshot is copied, 4 the question whether to
                                                         * paste over a snapshot of the loaded preset) */
#define VIEW R8(0x28185241u)                            /* 0 home, 4 the preset list */
#define PRESET_LOAD F(0x28104484u, int (*)(u32, u32))   /* (setlist, preset) */
#define LOADED_SETLIST R32(0x281ee468u)                  /* the loaded pair, as 0x281043c0 and 0x281043d4 give it, without */
#define LOADED_PRESET R32(0x281ee46cu)                   /* their lock: read on every tick while something waits */
#define HOME_TITLE F(0x280d5ac0u, void (*)(u32))        /* (home view) */
#define LIST_REFRESH F(0x280d0e20u, void (*)(u32))      /* (list view): both columns drawn anew */
#define LIST_ROWS F(0x280d0c78u, void (*)(u32))         /* (list view): the presets' column */
#define RENDER F(0x2808a060u, void (*)(int, int))
#define WIDGETS_UNLOCK F(0x2808ee44u, void (*)(void))   /* (WIDGETS_LOCK: browse_draw.c) */

static u32 br_preset_loaded(void) { return LOADED_SETLIST << 8 | (LOADED_PRESET & 0xffu); }

static u32 br_preset_context(void) { return 0; }        /* (the loaded pair and the count of loads say it all) */

/* after the core's load of it (br_source.preset) */
static int br_preset_done(u32 item) { return br_preset_loaded() == item; }     /* a load that failed leaves the pair as it was */

/* ---- home ---- */

static int br_home_shown(void) { return VIEW == 0 && R8(HOME); }

static void br_home_home(void)
{
    if (!br_home_shown()) return;
    R8(HOME + 0x19a0u) = (u8)LOADED_PRESET;
    R8(HOME + 0x19a1u) = 0;
    HOME_TITLE(HOME);
    RENDER(1, 0);
}

static const struct br_source br_home_source = { BR_PRESETS, 1, br_preset_loaded, br_preset_context, br_home_shown, 0,
                                                 br_preset_done, br_home_home, 1 };

/* in place of the countdown's start; the title is drawn right after */
void br_home_move(void)
{
    R8(HOME + 0x19a1u) = br_move(&br_home_source, LOADED_SETLIST << 8 | R8(HOME + 0x19a0u)) ? 0 : 30;
}

__attribute__((used)) static u32 br_home_grey(void)
{
    return R8(HOME + 0x19a1u) || br_waiting(BR_PRESETS, 0) == &br_home_source;
}

/* in place of the title's read of the countdown into r3 */
__attribute__((naked)) void br_home_pending(void)
{
    __asm__("push {r0, r1, r2, lr}\n bl br_home_grey\n mov r3, r0\n pop {r0, r1, r2, pc}\n");
}

__attribute__((used)) static int br_home_pressed(void) { return br_press(&br_home_source); }

/* in place of the press's first call (interrupts off, before it asks for the list) */
__attribute__((naked)) void br_home_press(void)
{
    __asm__("push {r3, lr}\n bl br_home_pressed\n pop.w {r3, lr}\n cbnz r0, 1f\n ldr.w pc, 2f\n"
            "1: ldr.w pc, 3f\n .p2align 2\n2: .word 0x28156b01\n3: .word 0x280919f7\n");     /* 3: the listener's end */
}

/* ---- list ---- */

/* (the setlists' column: a setlist that is opened starts on its own highlight) */
static int br_list_shown(void) { return VIEW == 4 && (u32)R8(LIST + 0x6cu) - 1u < 4u; }

static u32 br_list_context(void) { return R8(LIST + 0x6cu) == 4; }      /* the question puts the highlight back */

static u32 br_list_item(void) { return (u32)R8(LIST + 0x58u) << 8 | R8(LIST + 0x59u); }

/* In the setlists' column the setlist stays where the player has it. The firmware hides the presets' names there and draws
 * their rows as they were last set, so they are set on the loaded preset first. */
static void br_list_home(void)
{
    if (VIEW != 4) return;
    WIDGETS_LOCK();
    R8(LIST + 0x59u) = (u8)LOADED_PRESET;
    R8(LIST + 0x6du) = 0;
    if (R8(LIST + 0x6cu)) R8(LIST + 0x58u) = (u8)LOADED_SETLIST;
    else LIST_ROWS(LIST);
    LIST_REFRESH(LIST);
    WIDGETS_UNLOCK();
}

static int br_list_done(u32 item)
{
    if (!br_preset_done(item)) return 0;
    LIST_REFRESH(LIST);                                 /* (the notice of a load of the highlighted preset draws nothing) */
    return 1;
}

static const struct br_source br_list_source = { BR_PRESETS, 1, br_preset_loaded, br_list_context, br_list_shown, 0,
                                                 br_list_done, br_list_home, 1 };

/* in place of the call that reads the loaded setlist where the list is drawn, before its presets are */
u32 br_list_marks(void)
{
    u32 loaded = br_preset_loaded();
    br_marks.preset_faded = br_waiting(BR_PRESETS, 0) == &br_list_source;
    br_marks.preset_row = loaded >> 8 == R8(LIST + 0x58u) ? (s16)(loaded & 0xffu) : -1;
    return loaded >> 8;
}

static u8 br_list_start(void) { return br_move(&br_list_source, br_list_item()) ? 0 : 20; }

void br_list_move(void) { R8(LIST + 0x6du) = br_list_start(); }

static u8 br_list_ticks;

void br_list_knob(u32 view)
{
    br_list_ticks = br_list_start();
    br_list_marks();
    LIST_ROWS(view);
}

void br_list_count(void) { R8(LIST + 0x6du) = br_list_ticks; }

/* in place of the load of the first preset of a setlist that was opened; the list is drawn right after */
int br_list_enter(u32 setlist, u32 preset)
{
    if (br_mode(BR_PRESETS) != BR_AS_NOW && setlist == LOADED_SETLIST) R8(LIST + 0x59u) = (u8)LOADED_PRESET;
    if (br_arrive(&br_list_source, br_list_item())) return 0;
    __attribute__((musttail)) return PRESET_LOAD(setlist, preset);      /* (its stack: as deep as in the firmware) */
}

__attribute__((used)) static int br_list_pressed(void) { return !br_posted() && br_press(&br_list_source); }

/* in place of the press's read of the column into r5 (r1: the view) */
__attribute__((naked)) void br_list_press(void)
{
    __asm__("push {r1, lr}\n bl br_list_pressed\n pop.w {r1, lr}\n cbnz r0, 1f\n ldrb.w r5, [r1, #0x6c]\n bx lr\n"
            "1: ldr.w pc, 2f\n .p2align 2\n2: .word 0x280d0f95\n");                          /* the listener's end */
}

/* 1: the highlighted preset is not the loaded one, so the side panel's Move Preset and Rename Preset don't act. Looked up
 * here too, not only by what waits: both are saved. (Default: the firmware's own rules.) */
__attribute__((used)) static int br_list_other(void)
{
    return br_waiting(BR_PRESETS, 0) == &br_list_source
        || (br_mode(BR_PRESETS) != BR_AS_NOW && br_list_item() != br_preset_loaded());
}

__attribute__((used)) static int br_move_held(u32 event)
{
    return R8(event + 1) == 2 && br_list_other();       /* (code 4, the snapshots, goes on) */
}

__attribute__((naked)) void br_move_preset(void)
{
    __asm__("push {r0, r1, r2, lr}\n bl br_move_held\n mov ip, r0\n pop.w {r0, r1, r2, lr}\n cmp.w ip, #0\n it ne\n bxne lr\n"
            " push {r4, r5, lr}\n sub sp, #0x1c\n ldr.w pc, 1f\n .p2align 2\n1: .word 0x280d02b1\n");
}

/* in place of Rename Preset's first call (the name editor's view) */
__attribute__((naked)) void br_rename_preset(void)
{
    __asm__("push {r3, lr}\n bl br_list_other\n pop.w {r3, lr}\n cbnz r0, 1f\n ldr.w pc, 2f\n"
            "1: ldr.w pc, 3f\n .p2align 2\n2: .word 0x2809286d\n3: .word 0x280d0871\n");     /* 3: the case's end */
}

/* ---- every load ---- (the count has returned and everything is popped before the firmware's own code goes on) */

__attribute__((naked)) void br_at_load(void)
{
    __asm__("push {r0, r1, r2, r3, r4, lr}\n bl br_count_preset_load\n pop.w {r0, r1, r2, r3, r4, lr}\n"
            " push {r4, r5, r6, r7, lr}\n sub sp, #0x1c\n ldr.w pc, 1f\n .p2align 2\n1: .word 0x28104489\n");
}

__attribute__((naked)) void br_at_edit_load(void)
{
    __asm__("push {r0, r1, r2, r3, r4, lr}\n bl br_count_preset_load\n pop.w {r0, r1, r2, r3, r4, lr}\n"
            " push {r4, r5, r6, lr}\n mov r5, r0\n ldr.w pc, 1f\n .p2align 2\n1: .word 0x28104589\n");
}
