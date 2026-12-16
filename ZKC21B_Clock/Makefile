.DEFAULT_GOAL := build

PORT := targets/om6626
I2C ?= 0
CROSS_COMPILE ?= arm-none-eabi-
SDK_ROOT ?= $(CURDIR)/$(PORT)/.deps/freeink/sdk
UZLIB_ROOT ?= $(CURDIR)/$(PORT)/.deps/uzlib
QRCODE_ROOT ?= $(CURDIR)/$(PORT)/.deps/qrcode
PORT_ARGS := SDK_ROOT="$(abspath $(SDK_ROOT))" UZLIB_ROOT="$(abspath $(UZLIB_ROOT))" \
    QRCODE_ROOT="$(abspath $(QRCODE_ROOT))" CROSS_COMPILE="$(CROSS_COMPILE)"
IMAGE_DIR ?= $(PORT)/build/i2c$(I2C)
RELEASE_TAG ?= v0.1.8

.PHONY: deps host-deps build verify test release
deps:
	$(MAKE) -C $(PORT) $(PORT_ARGS) deps

host-deps:
	$(MAKE) -C $(PORT) $(PORT_ARGS) host-deps

build: deps
	$(MAKE) -C $(PORT) $(PORT_ARGS) I2C=$(I2C) all
	$(CROSS_COMPILE)gcc -mcpu=cortex-m4 -mthumb -Os -ffreestanding -fno-builtin \
	    -fno-unwind-tables -fno-asynchronous-unwind-tables -nostdlib \
	    -Wl,--section-start=.entry=0x2000f000,-Ttext=0x2000f200,--entry=run \
	    tools/ram-flash.c -o $(PORT)/build/i2c$(I2C)/ram-flash.elf
	$(CROSS_COMPILE)objcopy -O binary $(PORT)/build/i2c$(I2C)/ram-flash.elf $(PORT)/build/i2c$(I2C)/ram-flash.bin
	cd $(PORT)/build/i2c$(I2C) && shasum -a 256 opendisplay-zkc26b-nae4.bin opendisplay-zkc26b-nae4.hex ram-flash.bin > SHA256SUMS
	python3 tools/image_bundle.py $(PORT)/build/i2c$(I2C)

verify:
	python3 tools/image_bundle.py "$(IMAGE_DIR)"

test: host-deps
	$(MAKE) -C $(PORT) $(PORT_ARGS) I2C=0 test
	$(MAKE) -C $(PORT) $(PORT_ARGS) I2C=1 test
	./$(PORT)/build/i2c0/test_protocol --config > $(PORT)/build/i2c0/config.bin
	./$(PORT)/build/i2c1/test_protocol --config > $(PORT)/build/i2c1/config.bin
	python3 tools/check_config.py $(PORT)/build/i2c0/config.bin --variant 0
	python3 tools/check_config.py $(PORT)/build/i2c1/config.bin --variant 1

release: test
	$(MAKE) build I2C=0
	$(MAKE) build I2C=1
	python3 tools/package_release.py "$(RELEASE_TAG)" "$(abspath $(SDK_ROOT))" "$(abspath $(UZLIB_ROOT))" "$(abspath $(QRCODE_ROOT))"
