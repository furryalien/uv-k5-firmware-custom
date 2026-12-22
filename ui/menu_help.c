#include <string.h>

#include "driver/st7565.h"
#include "misc.h"
#include "ui/helper.h"
#include "ui/menu.h"
#include "ui/menu_help.h"

#ifdef ENABLE_MENU_HELP_SCREEN

uint8_t gMenuHelpState;

#ifdef ENABLE_MENU_HELP
// unpack a help text: a byte 0x80 + n is dictionary entry n, which can hold
// such bytes too, see gen_menu_help.py. Returns the new length of out.
static unsigned int DecodeHelp(const uint8_t *p, char *out, unsigned int n, unsigned int size)
{
    for (uint8_t c; (c = *p++) != 0; ) {
        if (c & 0x80) {
            const uint8_t *entry = gMenuHelpDict;
            for (c &= 0x7F; c > 0; c--)
                while (*entry++) {}
            n = DecodeHelp(entry, out, n, size);
        }
        else if (n < size - 1) {
            out[n++] = c;
        }
    }
    out[n] = 0;
    return n;
}

static void DrawHelpText(void)
{
    const uint8_t id = UI_MENU_GetCurrentMenuId();
    char          text[6 * 19];   // the generator wraps to 6 lines of 18 characters
    uint8_t       line = 1;

    UI_PrintStringSmallBold(MenuList[gMenuCursor].name, 0, 127, 0);

    if (id >= gMenuHelpOffsetCount || gMenuHelpOffset[id] == 0) {
        UI_PrintStringSmallNormal("No help", 0, 127, 3);
        return;
    }

    DecodeHelp(gMenuHelpText + gMenuHelpOffset[id], text, 0, sizeof(text));
    for (char *s = text; s != NULL && line < 7; line++) {
        char *nl = strchr(s, '\n');
        if (nl)
            *nl = 0;
        UI_PrintStringSmallNormal(s, 0, 0, line);
        s = nl ? nl + 1 : NULL;
    }

#ifdef ENABLE_MANUAL_QR
    if (line < 7)
        UI_PrintStringSmallNormal("* manual QR code", 0, 127, 6);
#endif
}
#endif

#ifdef ENABLE_MANUAL_QR
static void DrawQr(void)
{   // 2 x 2 pixels per module: 58 pixels, so the status line is used too
    const uint8_t x0 = (LCD_WIDTH - 58) / 2;
    const uint8_t y0 = (64 - 58) / 2;
#ifdef ENABLE_FEAT_F4HWN_INV
    const bool    inverted = gSetting_set_inv;   // keep the code dark on light
#else
    const bool    inverted = false;
#endif

    memset(gStatusLine, inverted ? 0xFF : 0, sizeof(gStatusLine));
    memset(gFrameBuffer, inverted ? 0xFF : 0, sizeof(gFrameBuffer));

    for (uint8_t r = 0; r < 29; r++) {
        for (uint8_t c = 0; c < 29; c++) {
            if (!((gManualQr[r * 4 + c / 8] >> (c % 8)) & 1))
                continue;
            for (uint8_t i = 0; i < 4; i++) {
                const uint8_t x = x0 + 2 * c + (i & 1);
                const uint8_t y = y0 + 2 * r + (i >> 1);
                uint8_t *byte = (y < 8) ? &gStatusLine[x] : &gFrameBuffer[(y - 8) / 8][x];
                const uint8_t bit = 1u << (y % 8);
                *byte = inverted ? (*byte & ~bit) : (*byte | bit);
            }
        }
    }

    ST7565_BlitStatusLine();
}
#endif

bool UI_DisplayMenuHelp(void)
{
    if (gMenuHelpState == MENU_HELP_OFF)
        return false;

    UI_DisplayClear();

#ifdef ENABLE_MANUAL_QR
    if (gMenuHelpState == MENU_HELP_QR)
        DrawQr();
#endif
#ifdef ENABLE_MENU_HELP
    if (gMenuHelpState == MENU_HELP_TEXT)
        DrawHelpText();
#endif

    ST7565_BlitFullScreen();
    return true;
}

#endif
