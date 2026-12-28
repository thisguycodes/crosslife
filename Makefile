# make deps   fetch dessen and the FreeInk SDK at the commits CrossPoint uses
# make        build/crosslife/{app.bin,manifest.json}, ready for the SD card
# make test   run the app in dessen's desktop runner
RISCV ?= riscv64-unknown-elf-
DEPS ?= deps
DESSEN_REV = ab09b6073d71b532e55215d8204bf746b216355b
FREEINK_REV = 4aee76c9d865acfadceb27cd3d44c725b46d9f57

SDK = $(DEPS)/dessen/sdk
RUNNER = $(DEPS)/dessen/build/dessen
OUT = build/crosslife
CFLAGS = -march=rv32im -mabi=ilp32 -Os -ffreestanding -nostdlib -mno-relax \
         -fno-tree-loop-distribute-patterns -Wall -Wextra -Werror -I$(SDK) \
         -T $(SDK)/app.ld -Wl,--no-warn-rwx-segments

all: $(OUT)/app.bin $(OUT)/manifest.json

$(OUT)/app.bin: life.c Makefile
	@mkdir -p $(OUT)
	$(RISCV)gcc $(CFLAGS) $(SDK)/crt0.S $(SDK)/rt.c life.c -o build/app.elf
	$(RISCV)objcopy -O binary build/app.elf $@

$(OUT)/manifest.json: manifest.json
	@mkdir -p $(OUT)
	cp $< $@

fetch = git init -q $(DEPS)/$(1) && git -C $(DEPS)/$(1) fetch -q --depth 1 \
        https://github.com/Free-Ink/$(1) $(2) && git -C $(DEPS)/$(1) checkout -q FETCH_HEAD

deps:
	$(call fetch,dessen,$(DESSEN_REV))
	$(call fetch,freeink-sdk,$(FREEINK_REV))

$(RUNNER):
	$(MAKE) -C $(DEPS)/dessen RUST=no build/dessen

test: all $(RUNNER)
	python3 tests/test_catalog.py
	python3 tests/test_life.py $(RUNNER) $(OUT)/app.bin

clean:
	rm -rf build

.PHONY: all deps test clean
