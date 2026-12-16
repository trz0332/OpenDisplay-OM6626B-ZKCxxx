#ifndef ZKC21B_CALENDAR_H
#define ZKC21B_CALENDAR_H

#include <stdbool.h>

/* Solar date -> lunar date. Returns false outside 1900-2099. */
bool cal_lunar(int y, int m, int d, int *ly, int *lm, int *ld, int *is_leap);

/* If the given solar date is one of the 24 solar terms, returns its
 * ASCII name (e.g. "DAXUE"), otherwise NULL. */
const char *cal_term_name(int y, int m, int d);

/* Index 0..23 of the solar term on that date, or -1. */
int cal_term_index(int y, int m, int d);

#endif
