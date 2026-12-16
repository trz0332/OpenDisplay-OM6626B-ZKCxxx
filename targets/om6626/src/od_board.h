/* SPDX-License-Identifier: GPL-3.0-only */
/* 板级差异集中在这个文件：几何、颜色映射、掉电保存、BLE 名字、NFC URL、版本号。
 *
 * 编译时用 -DOD_BOARD_42 选择 4.2"（ZKC42B-NE4），不定义则是 2.13"（ZKC21B-NAE4）。
 * 显示、启动页、日历排版这些“整块不一样”的部分放在各自的 .c 里：
 *   panel_21.c / panel_42.c
 *   boot_21.c  / boot_42.c
 *   cal_21.c   / cal_42.c
 * 其余（main / protocol / ble / nfc / board / led / calendar）两块板共用。
 */
#ifndef OD_BOARD_H
#define OD_BOARD_H

#if defined(OD_BOARD_42)

/* ---------- ZKC42B-NE4：4.2" 400x300 四色 ---------- */
#define OD_BOARD_NAME       "ZKC42B-NE4"
#define OD_WIDTH            400
#define OD_HEIGHT           300
/* 400 能被 4 整除，控制器行宽 = 可见宽度，不需要补齐 */
#define OD_STRIDE           400
#define OD_X_OFFSET         0

/* 设备名：OD-42BNE4-XXXXXX */
#define OD_BLE_NAME_PREFIX  "OD-42BNE4-"

/* 这块玻璃的 2bpp 颜色码与协议一致，不需要交换 2/3。
 * 换批次玻璃后若发现红黄反了，改成 1。 */
#define OD_SWAP_RED_YELLOW  0

/* 一帧 30,000 字节，塞不进 0x452000 的 12 KB 保留区 -> 不做掉电保存 */
#define OD_IMG_STORE_ENABLE 0

/* 400 能被 4 整除：面板缓冲就是主机帧，不需要独立的 panel_frame */
#define OD_FRAME_IS_IMAGE   1

#define OD_FW_PATCH         14

#else

/* ---------- ZKC21B-NAE4：2.13" 122x250 四色 ---------- */
#define OD_BOARD_NAME       "ZKC21B-NAE4"
#define OD_WIDTH            122
#define OD_HEIGHT           250
/* 控制器 RAM 行宽 128 像素（32 字节）；只有前 122 像素可见 */
#define OD_STRIDE           128
#define OD_X_OFFSET         0

/* 设备名：OD-21BNE4-XXXXXX */
#define OD_BLE_NAME_PREFIX  "OD-21BNE4-"

/* 2.13" 上 2=黄 3=红，与协议一致 */
#define OD_SWAP_RED_YELLOW  0

/* 7,625 字节可以放进 0x452000..0x454FFF（12 KB） */
#define OD_IMG_STORE_ENABLE 1

/* 122 不能被 4 整除：需要 8000 字节的面板缓冲来重打包 */
#define OD_FRAME_IS_IMAGE   0

#define OD_FW_PATCH         14

#endif

#endif /* OD_BOARD_H */
