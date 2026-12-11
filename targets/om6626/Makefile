.DEFAULT_GOAL := all

ROOT := ../..
SDK_ROOT ?= $(CURDIR)/.deps/freeink/sdk
UZLIB_ROOT ?= $(CURDIR)/.deps/uzlib
QRCODE_ROOT ?= $(CURDIR)/.deps/qrcode
SDK_REV := 8c6818d8d9adec6ff20ff3d51acd1e0ab660fa21
ROMLIB := $(SDK_ROOT)/hal/device/om6626/rom_lib/current/GCC
CROSS_COMPILE ?= arm-none-eabi-
CC := $(CROSS_COMPILE)gcc
OBJCOPY := $(CROSS_COMPILE)objcopy
HOST_CC ?= cc
I2C ?= 0
ifneq ($(I2C),0)
ifneq ($(I2C),1)
$(error I2C must be 0 or 1)
endif
endif
BUILD_DIR ?= build/i2c$(I2C)
OUT := $(BUILD_DIR)/opendisplay-zkc21b-nae4
ZLIB := $(UZLIB_ROOT)/src

SDK_C := $(addprefix common/,om_libc_retarget.c om_printf.c om_fifo.c om_list.c om_utils.c om_log.c) \
    $(addprefix components/,shell/shell.c shell/shell_cmd.c shell/shell_port.c \
        ble/common/ob_mem_heap.c evt/evt.c evt/evt_timer.c \
        crypto/sha256.c crypto/micro_ecc/uECC.c pm/pm.c mbr/mbr.c trace/trc_io.c) \
    $(addprefix hal/driver/common/,drv_isr.c drv_usart.c drv_usart_ex.c drv_wdt.c \
        drv_pmu_timer.c drv_cortex.c drv_24g.c drv_aes_hw.c drv_gpio.c drv_efuse.c \
        drv_sf_base.c drv_sf_sys.c drv_sf.c drv_dma.c drv_spi.c drv_i2c.c drv_rtc.c \
        drv_radio.c drv_tim.c drv_lp_tim.c drv_rng.c) \
    $(addprefix hal/driver/om6626/,drv_pinmux.c drv_pmu.c drv_rcc.c drv_calib.c \
        drv_calib_repair.c drv_adc.c) hal/device/om6626/system.c
SDK_ASM := $(addprefix hal/device/om6626/GCC/,system_asm.S startup.S)
SDK_INCLUDES := $(addprefix $(SDK_ROOT)/,bsp/include common include hal/CMSIS/Core/Include \
    hal/driver/include hal/device/include $(addprefix components/,shell eeprom ble/include \
        ble/controller/include ble/host/include ble/mesh/include nvds evt crypto \
        crypto/micro_ecc pm mbr trace))
APP_C := src/main.c src/ble.c src/board.c src/boot.c src/led.c src/panel.c src/protocol.c
ifeq ($(I2C),1)
APP_C += src/nfc.c
NFC_C := src/nfc.c
endif
ZIP_C := $(ZLIB)/adler32.c $(ZLIB)/od_zlib_stream.c
QR_C := $(QRCODE_ROOT)/qrcode.c
BUILD_SHA_INPUTS := $(sort $(APP_C) $(wildcard src/*.h) $(wildcard $(ROOT)/include/opendisplay_*.h)) \
    $(ZIP_C) $(QR_C) $(QRCODE_ROOT)/qrcode.h
BUILD_SHA := $(shell cat $(BUILD_SHA_INPUTS) | shasum -a 256 | cut -c 1-12)
BUILD_SHA_CPPFLAG := -DOD_BUILD_SHA='"$(BUILD_SHA)"'
OBJS := $(addprefix $(BUILD_DIR)/,$(APP_C:.c=.o)) \
    $(addprefix $(BUILD_DIR)/sdk/,$(SDK_C:.c=.o) $(SDK_ASM:.S=.o)) \
    $(addprefix $(BUILD_DIR)/zip/,$(notdir $(ZIP_C:.c=.o))) $(BUILD_DIR)/qr/qrcode.o

CPU := -mthumb -mcpu=cortex-m4
PROJECT_INCLUDES := -I$(ROOT)/include -I$(ZLIB) -I$(QRCODE_ROOT) -Isrc
CPPFLAGS += $(PROJECT_INCLUDES) $(addprefix -I,$(SDK_INCLUDES)) \
    -DCONFIG_OM6626A=1 -DCONFIG_LIB_PRESET_BLE_1PERIPHERAL -DCONFIG_AUTOCONF_PRESET \
    -D_start=main -DOD_ENABLE_I2C=$(I2C)
CFLAGS += $(CPU) -std=gnu99 -Os -g -fdata-sections -ffunction-sections \
    -fno-delete-null-pointer-checks -Wall -Wextra \
    "-fmacro-prefix-map=$(SDK_ROOT)=sdk" "-fmacro-prefix-map=$(UZLIB_ROOT)=uzlib"
LDFLAGS += $(CPU) -nostartfiles -static -N -T$(BUILD_DIR)/linker.ld -L$(ROMLIB) \
    -Wl,--gc-sections,-Map=$(OUT).map,--print-memory-usage
LDLIBS := --specs=nano.specs -lc -lnosys -lm $(ROMLIB)/rom_lib_ble_1peripheral.a

.PHONY: all deps host-deps sdk-check verify test clean
all: $(OUT).bin $(OUT).hex verify

deps: host-deps
	@if [ "$(abspath $(SDK_ROOT))" = "$(CURDIR)/.deps/freeink/sdk" ]; then \
	    sh $(ROOT)/tools/fetch-sdk.sh "$(SDK_ROOT)" "$(SDK_REV)"; \
	fi
	@$(MAKE) sdk-check

host-deps:
	@if [ "$(abspath $(UZLIB_ROOT))" = "$(CURDIR)/.deps/uzlib" ]; then \
	    sh $(ROOT)/tools/fetch-uzlib.sh "$(UZLIB_ROOT)"; \
	else \
	    checksums="$(abspath $(ROOT)/tools/uzlib.sha256)"; \
	    cd "$(UZLIB_ROOT)" && shasum -a 256 -c "$$checksums"; \
	fi
	@if [ "$(abspath $(QRCODE_ROOT))" = "$(CURDIR)/.deps/qrcode" ]; then \
	    sh $(ROOT)/tools/fetch-qrcode.sh "$(QRCODE_ROOT)"; \
	else \
	    checksums="$(abspath $(ROOT)/tools/qrcode.sha256)"; \
	    cd "$(QRCODE_ROOT)" && shasum -a 256 -c "$$checksums"; \
	fi

sdk-check:
	@test -f "$(ROMLIB)/rom_lib_ble_1peripheral.a" || \
	    { echo "OnMicro SDK missing. Run make deps or set SDK_ROOT."; exit 1; }

$(BUILD_DIR)/linker.ld: Makefile | sdk-check
	@mkdir -p "$(@D)"
	@sed -e 's/LENGTH = 1012K/LENGTH = 312K/' -e 's/__STACK_SIZE = 0x800;/__STACK_SIZE = 0x1000;/' \
	    "$(ROMLIB)/linker_flash.ld" > "$@"
	@grep -q 'ORIGIN = 0x00404000, LENGTH = 312K' "$@"

$(BUILD_DIR)/src/protocol.o: CPPFLAGS += $(BUILD_SHA_CPPFLAG)
$(BUILD_DIR)/src/protocol.o: $(BUILD_SHA_INPUTS)

$(BUILD_DIR)/src/%.o: src/%.c Makefile | sdk-check
	@mkdir -p "$(@D)"
	$(CC) $(CPPFLAGS) $(CFLAGS) -Werror -MMD -MP -c $< -o $@

$(BUILD_DIR)/zip/%.o: $(ZLIB)/%.c Makefile
	@mkdir -p "$(@D)"
	$(CC) $(PROJECT_INCLUDES) $(CFLAGS) -MMD -MP -c $< -o $@

$(BUILD_DIR)/qr/qrcode.o: $(QR_C) Makefile
	@mkdir -p "$(@D)"
	$(CC) $(PROJECT_INCLUDES) $(CFLAGS) -MMD -MP -c $< -o $@

$(BUILD_DIR)/sdk/%.o: $(SDK_ROOT)/%.c Makefile | sdk-check
	@mkdir -p "$(@D)"
	$(CC) $(CPPFLAGS) $(CFLAGS) -w -MMD -MP -c $< -o $@

$(BUILD_DIR)/sdk/%.o: $(SDK_ROOT)/%.S Makefile | sdk-check
	@mkdir -p "$(@D)"
	$(CC) $(CPPFLAGS) $(CPU) -MMD -MP -c $< -o $@

$(OUT).elf: $(BUILD_DIR)/linker.ld $(OBJS)
	$(CC) $(LDFLAGS) $(OBJS) $(LDLIBS) -o $@

$(OUT).bin: $(OUT).elf
	$(OBJCOPY) -O binary $< $@

$(OUT).hex: $(OUT).elf
	$(OBJCOPY) -O ihex $< $@

verify: $(OUT).bin $(OUT).hex
	python3 $(ROOT)/tools/verify_image.py $(OUT).bin $(OUT).hex

test:
	@mkdir -p "$(BUILD_DIR)"
	$(HOST_CC) -std=c11 -Wall -Wextra -Werror $(PROJECT_INCLUDES) -DOD_ENABLE_I2C=$(I2C) $(BUILD_SHA_CPPFLAG) \
	    tests/test_protocol.c src/protocol.c src/boot.c src/led.c $(NFC_C) $(ZIP_C) $(QR_C) -lz -o $(BUILD_DIR)/test_protocol
	$(BUILD_DIR)/test_protocol
	$(HOST_CC) -std=c11 -Wall -Wextra -Werror $(PROJECT_INCLUDES) \
	    tests/test_panel.c src/panel.c -o $(BUILD_DIR)/test_panel
	$(BUILD_DIR)/test_panel

clean:
	rm -rf build

-include $(OBJS:.o=.d)

