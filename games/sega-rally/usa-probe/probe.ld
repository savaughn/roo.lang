/* Sega Rally (USA) timing probe: code and data from 0x02800000, the log at a fixed
 * BLOB offset (0x10000 = 0x02810000) so the firmware's readout needs no symbol. */
OUTPUT_FORMAT("elf32-sh")
ENTRY(_start)
SECTIONS {
  . = 0x02800000;
  .text : { KEEP(*(.text.start)) *(.text*) *(.rodata*) }
  .data : { *(.data*) }
  . = 0x02810000;
  .log : { KEEP(*(.log)) }
  .bss : { *(.bss*) *(COMMON) }
  __roo_end = .;
  /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) }
}
