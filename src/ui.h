#ifndef INSTALLER_UI_H
#define INSTALLER_UI_H

#include <stdbool.h>
#include <stdint.h>

#define UI_WIDTH 624
#define UI_HEIGHT 400
#define UI_LARGE_WIDTH (UI_WIDTH * 5 / 4)
#define UI_LARGE_HEIGHT (UI_HEIGHT * 5 / 4)
#define UI_BACKDROP UINT32_C(0x0c1514)

enum UiKey { UI_NEXT, UI_PREVIOUS, UI_ACTIVATE, UI_ESCAPE };

struct Ui {
    uint32_t pixels[UI_LARGE_WIDTH * UI_LARGE_HEIGHT];
    int focus;
    int hover;
    bool quit;
    bool enlarged;
    bool can_enlarge;
    const char *input;
    const char *backend;
    const char *boot;
    char system[120];
    char memory[40];
};

struct UiView {
    int left;
    int top;
    int width;
    int height;
};

void ui_init(struct Ui *ui, const char *backend);
struct UiView ui_view(struct Ui *ui, int width, int height);
void ui_draw(struct Ui *ui);
void ui_key(struct Ui *ui, enum UiKey key);
void ui_pointer(struct Ui *ui, struct UiView view, int x, int y, bool click);

#endif
