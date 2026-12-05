#include "roo.h"

#define SCENARIO_START 0x20204000u
#define SCENARIO_END   0x20208000u
#define INIT_LITERAL   0x06063768u
#define NATIVE_INIT    0x0604caa4u
#define MAX_RECORDS    128u
#define MAX_TOKENS     64u

/* T-20115G V1.001 only. The three scenario handlers share INIT_LITERAL.
 * Store complete short records for offline matching against archive members. */
struct message_record {
    roo_u32 offset;
    roo_u32 style;
    roo_u16 count;
    roo_u16 tokens[MAX_TOKENS];
};

static volatile struct message_record records[MAX_RECORDS];
static volatile roo_u32 observed;

static void trace_message(const roo_u16 *message, roo_u32 style)
{
    const roo_u32 address = (roo_u32)message;
    if (observed < MAX_RECORDS && address >= SCENARIO_START + 16u &&
        address < SCENARIO_END - 1u && !(address & 1u)) {
        const roo_u32 count = message[0];
        if (count && count <= MAX_TOKENS &&
            count <= (SCENARIO_END - address - 2u) / 2u) {
            volatile struct message_record *record = &records[observed];
            record->offset = address - SCENARIO_START;
            record->style = style;
            record->count = count;
            for (roo_u32 index = 0; index < count; ++index)
                record->tokens[index] = message[index + 1u];
            ++observed;
            roo_boot_info.user[2] = observed;
        }
    }
    ((void (*)(const roo_u16 *, roo_u32))NATIVE_INIT)(message, style);
}

void roo_main(void)
{
    const roo_u32 expected = NATIVE_INIT;
    const roo_u32 replacement = (roo_u32)&trace_message;
    if (roo_patch_bytes((void *)INIT_LITERAL, &expected, &replacement, 4u)) {
        roo_boot_info.user[0] = (roo_u32)records;
        roo_boot_info.user[1] = sizeof(records[0]);
    }
}
