#ifndef UI_MENU_HELP_H
#define UI_MENU_HELP_H

#include <stdbool.h>
#include <stdint.h>

// * on a menu item shows its help (ENABLE_MENU_HELP), * again a QR code of the
// manual URL (ENABLE_MANUAL_QR); any other key goes back to the menu

#if defined(ENABLE_MENU_HELP) || defined(ENABLE_MANUAL_QR)
    #define ENABLE_MENU_HELP_SCREEN

    enum {
        MENU_HELP_OFF = 0,
        MENU_HELP_TEXT,
        MENU_HELP_QR
    };

    extern uint8_t gMenuHelpState;

    bool UI_DisplayMenuHelp(void);   // draws the help or QR screen, false when none is shown
#endif

#ifdef ENABLE_MENU_HELP
    // generated from ui/menu_help.txt by utils/gen_menu_help.py
    extern const uint8_t  gMenuHelpText[];
    extern const uint8_t  gMenuHelpDict[];
    extern const uint16_t gMenuHelpOffset[];
    extern const uint8_t  gMenuHelpOffsetCount;
#endif

#ifdef ENABLE_MANUAL_QR
    extern const uint8_t  gManualQr[29 * 4];
#endif

#endif
