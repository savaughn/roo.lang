/* Hot image: per-frame code, literal pools, state and caption caches, linked at the start of the
 * 8 KB HOT region of high work RAM (0x06080000..0x06082000). build.py extracts the loaded part
 * with objcopy; eva_install copies it there, zeroes the .bss part and the rest of the region.
 * Everything between eva_hot_text_start and eva_hot_text_end is checksummed. */
OUTPUT_FORMAT("elf32-sh")
ENTRY(_eva_movie_hook)
SECTIONS {
  . = 0x06080000;
  .text : {
    _eva_hot_text_start = .;
    *(.text*) *(.rodata*)
    . = ALIGN(4);
    _eva_hot_text_end = .;
  }
  .data : { *(.data*) }
  .bss : {
    _eva_hot_bss_start = .;
    *(.bss*) *(COMMON)
    . = ALIGN(4);
    _eva_hot_bss_end = .;
  }
  ASSERT(_eva_hot_bss_end <= 0x06082000, "hot image exceeds the 8 KB HOT region")
  /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) }
}
