OUTPUT_FORMAT("elf32-sh")
ENTRY(_start)
SECTIONS {
  . = 0x02800000;
  .text : { KEEP(*(.text.start)) *(.text*) *(.rodata*) }
  .data : { *(.data*) }
  .bss : { *(.bss*) *(COMMON) }
  __roo_end = .;
  /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) }
}
