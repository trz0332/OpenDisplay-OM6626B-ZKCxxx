#include "om.h"
#include "om_driver.h"
#include "evt_timer.h"
#include "board.h"

static const pin_config_t led_pwm_pins[] = {
    {OD_LED_R, {PINMUX_PAD4_TIMER0_IO1_CFG},  PMU_PIN_MODE_PP, PMU_PIN_DRIVER_CURRENT_NORMAL},
    {OD_LED_B, {PINMUX_PAD17_TIMER0_IO2_CFG}, PMU_PIN_MODE_PP, PMU_PIN_DRIVER_CURRENT_NORMAL},
    {OD_LED_G, {PINMUX_PAD18_TIMER0_IO3_CFG}, PMU_PIN_MODE_PP, PMU_PIN_DRIVER_CURRENT_NORMAL},
};

static const pin_config_t led_gpio_pins[] = {
    {OD_LED_R, {PINMUX_PAD4_GPIO_MODE_CFG},  PMU_PIN_MODE_PP, PMU_PIN_DRIVER_CURRENT_NORMAL},
    {OD_LED_B, {PINMUX_PAD17_GPIO_MODE_CFG}, PMU_PIN_MODE_PP, PMU_PIN_DRIVER_CURRENT_NORMAL},
    {OD_LED_G, {PINMUX_PAD18_GPIO_MODE_CFG}, PMU_PIN_MODE_PP, PMU_PIN_DRIVER_CURRENT_NORMAL},
};

static const gpio_config_t led_gpio[] = {
    {OM_GPIO0, OD_LED_R, GPIO_DIR_OUTPUT, GPIO_LEVEL_HIGH, GPIO_TRIG_NONE},
    {OM_GPIO0, OD_LED_B, GPIO_DIR_OUTPUT, GPIO_LEVEL_HIGH, GPIO_TRIG_NONE},
    {OM_GPIO0, OD_LED_G, GPIO_DIR_OUTPUT, GPIO_LEVEL_HIGH, GPIO_TRIG_NONE},
};

static evt_timer_t led_timer;
static bool led_pwm_active;

static const pin_config_t control_pins[] = {
    {OD_EPD_DC,     {PINMUX_PAD20_GPIO_MODE_CFG}, PMU_PIN_MODE_PP,    PMU_PIN_DRIVER_CURRENT_NORMAL},
    {OD_EPD_RESET,  {PINMUX_PAD16_GPIO_MODE_CFG}, PMU_PIN_MODE_PP,    PMU_PIN_DRIVER_CURRENT_NORMAL},
    {OD_EPD_ENABLE, {PINMUX_PAD7_GPIO_MODE_CFG},  PMU_PIN_MODE_PP,    PMU_PIN_DRIVER_CURRENT_NORMAL},
    {OD_EPD_BUSY,   {PINMUX_PAD3_GPIO_MODE_CFG},  PMU_PIN_MODE_FLOAT, PMU_PIN_DRIVER_CURRENT_NORMAL},
};

static const gpio_config_t control_gpio[] = {
    {OM_GPIO0, OD_EPD_DC,     GPIO_DIR_OUTPUT, GPIO_LEVEL_LOW, GPIO_TRIG_NONE},
    {OM_GPIO0, OD_EPD_RESET,  GPIO_DIR_OUTPUT, GPIO_LEVEL_LOW, GPIO_TRIG_NONE},
    {OM_GPIO0, OD_EPD_ENABLE, GPIO_DIR_OUTPUT, GPIO_LEVEL_LOW, GPIO_TRIG_NONE},
    {OM_GPIO0, OD_EPD_BUSY,   GPIO_DIR_INPUT,  GPIO_LEVEL_LOW, GPIO_TRIG_NONE},
};

static const pin_config_t spi_pins[] = {
    {OD_EPD_SCLK, {PINMUX_PAD15_SPI1_SCK_CFG}, PMU_PIN_MODE_PP, PMU_PIN_DRIVER_CURRENT_NORMAL},
    {OD_EPD_MOSI, {PINMUX_PAD21_SPI1_DO_CFG},  PMU_PIN_MODE_PP, PMU_PIN_DRIVER_CURRENT_NORMAL},
    {OD_EPD_CS,   {PINMUX_PAD22_SPI1_CS_CFG},  PMU_PIN_MODE_PP, PMU_PIN_DRIVER_CURRENT_NORMAL},
};

static const pin_config_t idle_spi_pins[] = {
    {OD_EPD_SCLK, {PINMUX_PAD15_GPIO_MODE_CFG}, PMU_PIN_MODE_FLOAT, PMU_PIN_DRIVER_CURRENT_NORMAL},
    {OD_EPD_MOSI, {PINMUX_PAD21_GPIO_MODE_CFG}, PMU_PIN_MODE_FLOAT, PMU_PIN_DRIVER_CURRENT_NORMAL},
    {OD_EPD_CS,   {PINMUX_PAD22_GPIO_MODE_CFG}, PMU_PIN_MODE_FLOAT, PMU_PIN_DRIVER_CURRENT_NORMAL},
};

#define ARRAY_COUNT(array) (sizeof(array) / sizeof((array)[0]))

static void gpio_write(uint8_t pad, bool high)
{
    drv_gpio_write(OM_GPIO0, GPIO_MASK(pad), high ? GPIO_LEVEL_HIGH : GPIO_LEVEL_LOW);
}

bool board_led_color(uint8_t red, uint8_t green, uint8_t blue)
{
    if (!(red | green | blue)) {
        if (led_pwm_active) {
            drv_pin_init(led_gpio_pins, ARRAY_COUNT(led_gpio_pins));
            drv_tim_pwm_output_stop(OM_TIM0, TIM_CHAN_ALL);
            led_pwm_active = false;
        }
        return true;
    }

    const tim_pwm_output_config_t pwm = {
        .cnt_freq = 1000000, .period_cnt = 100,
        .chan = {
            [TIM_CHAN_1] = {1, {TIM_PWM_POL_ACTIVE_LOW, red, false}},
            [TIM_CHAN_2] = {1, {TIM_PWM_POL_ACTIVE_LOW, blue, false}},
            [TIM_CHAN_3] = {1, {TIM_PWM_POL_ACTIVE_LOW, green, false}},
        },
    };
    if (drv_tim_pwm_output_start(OM_TIM0, &pwm) != OM_ERROR_OK) return false;
    drv_pin_init(led_pwm_pins, ARRAY_COUNT(led_pwm_pins));
    led_pwm_active = true;
    return true;
}

static void led_timer_expired(evt_timer_t *timer, void *parameter)
{
    (void)timer;
    (void)parameter;
    od_led_tick();
}

bool board_led_delay(uint16_t delay_ms)
{
    return evt_timer_set(&led_timer, delay_ms, EVT_TIMER_ONE_SHOT, led_timer_expired, NULL);
}

void board_led_cancel(void)
{
    evt_timer_del(&led_timer);
    board_led_color(0, 0, 0);
}

#if OD_ENABLE_I2C
static bool i2c_ready;
static struct BoardI2cTrace i2c_trace;

/* The ZKC21B-NAE4 factory NTAG init drives GPIO19 high before I2C access. */
static const pin_config_t ntag_pin = {
    OD_NTAG_ENABLE, {PINMUX_PAD19_GPIO_MODE_CFG}, PMU_PIN_MODE_PU, PMU_PIN_DRIVER_CURRENT_MAX
};
static const gpio_config_t ntag_gpio = {
    OM_GPIO0, OD_NTAG_ENABLE, GPIO_DIR_OUTPUT, GPIO_LEVEL_HIGH, GPIO_TRIG_NONE
};

/* The SDK's blocking calls can wait indefinitely after a hardware timeout.
 * Keep one PMU deadline for the whole transaction and leave IRQs enabled. */
static bool i2c_wait(uint32_t set, uint32_t clear, uint32_t start)
{
    const uint32_t errors = I2C_INTR_TX_ABRT_MASK | I2C_INTR_TIME_OUT_MASK |
                            I2C_INTR_RX_UNDER_MASK | I2C_INTR_RX_OVER_MASK;
    do {
        if (OM_I2C0->RAW_INTR_STAT & errors) return false;
        uint32_t status = OM_I2C0->STATUS;
        if ((status & set) == set && (status & clear) == 0) return true;
    } while (board_now() - start < OD_TICKS(30u));
    return false;
}

static bool i2c_message(uint8_t address, const uint8_t *tx, uint16_t tx_len,
                        uint8_t *rx, uint16_t rx_len)
{
    i2c_trace.phase = rx_len ? BOARD_I2C_RX : BOARD_I2C_TX;
    OM_I2C0->ENABLE = 0;
    OM_I2C0->INTR_MASK = 0;
    (void)OM_I2C0->CLR_INTR;
    OM_I2C0->CLR_TIME_OUT = I2C_CLR_TIME_OUT_MASK;
    OM_I2C0->TAR = address;
    OM_I2C0->CON1 = I2C_CON1_TX_ENABLE;
    OM_I2C0->ENABLE = 1;
    uint32_t start = board_now();
    for (uint16_t i = 0; i < tx_len; ++i) {
        if (!i2c_wait(I2C_STATUS_TFNF_MASK, 0, start)) return false;
        OM_I2C0->DATA_CMD = tx[i];
    }
    if (rx_len != 0) {
        OM_I2C0->CON1 = rx_len | I2C_CON1_RX_ENABLE | I2C_CON1_READBYTES_UPDATE;
        for (uint16_t i = 0; i < rx_len; ++i) {
            if (!i2c_wait(I2C_STATUS_RFNE_MASK, 0, start)) return false;
            rx[i] = (uint8_t)OM_I2C0->DATA_CMD;
        }
    }
    i2c_trace.phase = rx_len ? BOARD_I2C_RX_STOP : BOARD_I2C_TX_STOP;
    do {
        if (OM_I2C0->RAW_INTR_STAT & I2C_INTR_STOP_DET_MASK)
            return i2c_wait(I2C_STATUS_TFE_MASK, I2C_STATUS_MST_ACTIVITY_MASK, start);
        if (!i2c_wait(0, 0, start)) return false;
    } while (board_now() - start < OD_TICKS(30u));
    return false;
}

static bool i2c_transfer(uint8_t address, const uint8_t *tx, uint16_t tx_len,
                         uint8_t *rx, uint16_t rx_len)
{
    const uint32_t gpio = OM_GPIO0->DATA;
    i2c_trace = (struct BoardI2cTrace){.phase = BOARD_I2C_NOT_READY,
        .pins = (uint8_t)((gpio & 3u) | ((gpio >> OD_NTAG_ENABLE) & 1u) << 2)};
    if (!i2c_ready) return false;
    if (address < 0x08 || address > 0x77 || tx_len > 255 || rx_len > 255) {
        i2c_trace.phase = BOARD_I2C_ARGUMENT;
        return false;
    }
    /* GPIO0/1 are SWD at idle. An attached debugger keeps ownership. */
    const uint32_t mux_mask = 0x00003f3f;
    const uint32_t pins = GPIO_MASK(OD_I2C_SCL) | GPIO_MASK(OD_I2C_SDA);
    if (CoreDebug->DHCSR & CoreDebug_DHCSR_C_DEBUGEN_Msk) {
        i2c_trace.phase = BOARD_I2C_DEBUG;
        return false;
    }
    if (OM_SYS->PINMUX[0] & mux_mask) {
        i2c_trace.phase = BOARD_I2C_PINMUX;
        return false;
    }
    const uint32_t open_drain = OM_PMU->GPIO_ODE_CTRL & pins;
    const uint32_t pull_up = OM_PMU->GPIO_PU_CTRL & pins;
    const uint32_t pull_down = OM_PMU->GPIO_PD_CTRL & pins;
    drv_pmu_pin_mode_set(pins, PMU_PIN_MODE_OD_PU);
    OM_SYS->PINMUX[0] = (OM_SYS->PINMUX[0] & ~mux_mask) |
                         PINMUX_PAD0_I2C0_SCK_CFG | (PINMUX_PAD1_I2C0_SDA_CFG << 8);
    /* NT3H1201 sends the memory pointer and data as separate STOP-terminated messages. */
    bool ok = tx_len == 0 || i2c_message(address, tx, tx_len, NULL, 0);
    if (ok && rx_len != 0) ok = i2c_message(address, NULL, 0, rx, rx_len);
    i2c_trace.status = (uint8_t)OM_I2C0->STATUS;
    i2c_trace.control = (uint8_t)OM_I2C0->CON;
    i2c_trace.interrupts = (uint16_t)OM_I2C0->RAW_INTR_STAT;
    i2c_trace.abort = (uint16_t)OM_I2C0->TX_ABRT_SOURCE;
    if (ok) i2c_trace.phase = BOARD_I2C_DONE;
    OM_I2C0->ENABLE = 0;
    OM_PMU->GPIO_ODE_CTRL = (OM_PMU->GPIO_ODE_CTRL & ~pins) | open_drain;
    OM_PMU->GPIO_PU_CTRL = (OM_PMU->GPIO_PU_CTRL & ~pins) | pull_up;
    OM_PMU->GPIO_PD_CTRL = (OM_PMU->GPIO_PD_CTRL & ~pins) | pull_down;
    OM_SYS->PINMUX[0] &= ~mux_mask;
    return ok;
}

struct BoardI2cTrace board_i2c_trace(void)
{
    return i2c_trace;
}

bool board_i2c_read(uint8_t address, const uint8_t *prefix, uint16_t prefix_len,
                    uint8_t *data, uint16_t length)
{
    return (prefix_len == 0 || prefix) && data && length != 0 &&
           i2c_transfer(address, prefix, prefix_len, data, length);
}

bool board_i2c_write(uint8_t address, const uint8_t *data, uint16_t length)
{
    return data && length != 0 && i2c_transfer(address, data, length, NULL, 0);
}

void board_i2c_eeprom_delay(void)
{
    uint32_t start = board_now();
    while (board_now() - start < OD_TICKS(6u)) {}
}
#endif

void board_init(void)
{
    drv_pmu_dcdc_enable(true);
    drv_pmu_select_32k(PMU_32K_SEL_RC);
    drv_pmu_pin_io13_reset_mode_enable(true);
    drv_pin_init(control_pins, ARRAY_COUNT(control_pins));
    drv_gpio_init(control_gpio, ARRAY_COUNT(control_gpio));
    board_epd_power_off();
    drv_gpio_init(led_gpio, ARRAY_COUNT(led_gpio));
    drv_pin_init(led_gpio_pins, ARRAY_COUNT(led_gpio_pins));
    drv_tim_init(OM_TIM0);
#if OD_ENABLE_I2C
    const i2c_config_t config = {.mode = I2C_MODE_MASTER, .speed = I2C_SPEED_100K};
    drv_pin_init(&ntag_pin, 1);
    drv_gpio_init(&ntag_gpio, 1);
    i2c_ready = drv_i2c_init(OM_I2C0, &config) == OM_ERROR_OK;
#endif
}

uint32_t board_now(void)
{
    return drv_pmu_timer_cnt_get();
}

bool board_epd_power_on(void)
{
    spi_config_t config = {
        .freq = 8000000,
        .mode = SPI_MODE_0,
        .role = SPI_ROLE_MASTER,
        .wire = SPI_WIRE_3,
        .first_bit = SPI_MSB_FIRST,
        .cs_valid = SPI_CS_LOW,
    };
    drv_pin_init(spi_pins, ARRAY_COUNT(spi_pins));
    if (drv_spi_init(OM_SPI1, &config) != OM_ERROR_OK) return false;
    gpio_write(OD_EPD_ENABLE, true);
    return true;
}

void board_epd_power_off(void)
{
    drv_pin_init(idle_spi_pins, ARRAY_COUNT(idle_spi_pins));
    gpio_write(OD_EPD_DC, false);
    gpio_write(OD_EPD_RESET, false);
    gpio_write(OD_EPD_ENABLE, false);
}

void board_epd_reset(bool high)
{
    gpio_write(OD_EPD_RESET, high);
}

bool board_epd_ready(void)
{
    return drv_gpio_read(OM_GPIO0, GPIO_MASK(OD_EPD_BUSY)) != 0;
}

bool board_epd_send(bool data, const uint8_t *bytes, uint16_t length)
{
    gpio_write(OD_EPD_DC, data);
    return drv_spi_transfer(OM_SPI1, bytes, length, NULL, 0, 20) == OM_ERROR_OK;
}
