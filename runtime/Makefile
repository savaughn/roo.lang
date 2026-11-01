CROSS_COMPILE ?= $(if $(wildcard ../toolchain/sh-elf/bin/sh-elf-gcc),../toolchain/sh-elf/bin/sh-elf-,sh-elf-)
CC = $(CROSS_COMPILE)gcc
OBJCOPY = $(CROSS_COMPILE)objcopy
NM = $(CROSS_COMPILE)nm

all: entry.bin

entry.o: entry.S
	$(CC) -m2 -c $< -o $@

patch.o: patch.c
	$(CC) -m2 -Os -std=c99 -fno-builtin -c $< -o $@

vblank.o: vblank.c font_latin.h
	$(CC) -m2 -Os -std=c99 -fno-builtin -c $< -o $@

entry.elf: entry.o patch.o vblank.o ldscript
	$(CC) -m2 -nostartfiles -nostdlib -T ldscript entry.o patch.o vblank.o -lgcc -o $@

entry.bin: entry.elf
	$(OBJCOPY) -O binary $< $@
	$(NM) -n entry.elf | tail -3

clean:
	rm -f entry.o patch.o vblank.o entry.elf entry.bin
