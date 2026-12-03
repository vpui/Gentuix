#include "ui.h"

#include <stddef.h>
#include <stdio.h>
#include <string.h>
#include <sys/utsname.h>
#include <unistd.h>

struct Glyph {
    unsigned codepoint;
    unsigned offset;
    int width, height, left, top, advance;
};

struct Font {
    const struct Glyph *glyphs;
    size_t count;
    const unsigned char *pixels;
};

#include "font.inc"

enum Face { SMALL, BODY, LABEL, TITLE };
enum Button { TRY_INPUT, SCALE, EXIT, BUTTON_COUNT };

static const uint32_t foreground = 0xeef5ef;
static const uint32_t muted = 0xb4c6bb;
static const uint32_t accent = 0xaeebc2;
static const uint32_t panel = 0x202f2b;
static const uint32_t border = 0x40564b;

static const struct ButtonRect { int x, width; } buttons[] = {
    {28, 180}, {220, 166}, {480, 116}
};
enum { BUTTON_Y = 341, BUTTON_HEIGHT = 40 };

static int scale(const struct Ui *ui, int value)
{
    return ui->enlarged ? value * 5 / 4 : value;
}

static void fill(struct Ui *ui, int x, int y, int width, int height, uint32_t color)
{
    int stride = scale(ui, UI_WIDTH);
    int right = scale(ui, x + width);
    int bottom = scale(ui, y + height);
    int left = scale(ui, x);
    for (int row = scale(ui, y); row < bottom; ++row)
        for (int col = left; col < right; ++col)
            ui->pixels[row * stride + col] = color;
}

static unsigned codepoint(const unsigned char **current)
{
    const unsigned char *p = *current;
    unsigned first = *p++;
    unsigned value = first;

    if (first >= 0xc2 && first <= 0xdf && (*p & 0xc0) == 0x80) {
        value = ((first & 0x1f) << 6) | (*p++ & 0x3f);
    } else if (first >= 0xe0 && first <= 0xef && (p[0] & 0xc0) == 0x80 &&
               (p[1] & 0xc0) == 0x80) {
        value = ((first & 0x0f) << 12) | ((p[0] & 0x3f) << 6) | (p[1] & 0x3f);
        p += 2;
    }
    *current = p;
    return value;
}

static const struct Glyph *find_glyph(const struct Font *font, unsigned cp)
{
    if (cp >= 32 && cp <= 126)
        return &font->glyphs[cp - 32];

    for (size_t i = 95; i < font->count; ++i)
        if (font->glyphs[i].codepoint == cp)
            return &font->glyphs[i];

    return &font->glyphs['?' - 32];
}

static uint32_t blend(uint32_t background, uint32_t color, unsigned alpha)
{
    uint32_t result = 0;
    for (unsigned shift = 0; shift <= 16; shift += 8) {
        unsigned base = (background >> shift) & 255;
        unsigned target = (color >> shift) & 255;
        result |= ((base * (255 - alpha) + target * alpha + 127) / 255) << shift;
    }
    return result;
}

static void text(struct Ui *ui, enum Face face, int x, int baseline, int right,
                 uint32_t color, const char *value)
{
    const struct Font *font = &fonts[face + (ui->enlarged ? 4 : 0)];
    int stride = scale(ui, UI_WIDTH);
    x = scale(ui, x);
    baseline = scale(ui, baseline);
    right = scale(ui, right);
    const unsigned char *current = (const unsigned char *)value;

    while (*current) {
        const struct Glyph *glyph = find_glyph(font, codepoint(&current));
        if (x + glyph->left + glyph->width > right)
            return;
        for (int row = 0; row < glyph->height; ++row) {
            for (int col = 0; col < glyph->width; ++col) {
                uint32_t *dest = &ui->pixels[(baseline + glyph->top + row) * stride
                                             + x + glyph->left + col];
                unsigned alpha = font->pixels[glyph->offset + row * glyph->width + col];
                if (alpha)
                    *dest = blend(*dest, color, alpha);
            }
        }
        x += glyph->advance;
    }
}

void ui_init(struct Ui *ui, const char *backend)
{
    memset(ui, 0, sizeof *ui);
    ui->hover = -1;
    ui->backend = backend;
    ui->boot = access("/sys/firmware/efi", F_OK) == 0 ? "UEFI" : "BIOS";
    ui->input = "Tab wybiera przycisk, Enter go uruchamia, Esc zamyka ekran.";
    snprintf(ui->system, sizeof ui->system, "Nie można odczytać wersji");
    snprintf(ui->memory, sizeof ui->memory, "Nie można odczytać");

    struct utsname machine;
    if (uname(&machine) == 0)
        snprintf(ui->system, sizeof ui->system, "%.22s / %.73s", machine.machine, machine.release);

    FILE *file = fopen("/proc/meminfo", "r");
    if (file) {
        unsigned long kib = 0;
        if (fscanf(file, "MemTotal: %lu kB", &kib) == 1)
            snprintf(ui->memory, sizeof ui->memory, "%lu MiB", kib / 1024);
        fclose(file);
    }
}

struct UiView ui_view(struct Ui *ui, int width, int height)
{
    ui->can_enlarge = width >= UI_LARGE_WIDTH && height >= UI_LARGE_HEIGHT;
    if (!ui->can_enlarge)
        ui->enlarged = false;
    if (!ui->can_enlarge && ui->focus == SCALE)
        ui->focus = EXIT;
    int content_width = scale(ui, UI_WIDTH);
    int content_height = scale(ui, UI_HEIGHT);

    return (struct UiView) {(width - content_width) / 2, (height - content_height) / 2,
                           content_width, content_height};
}

static void button(struct Ui *ui, enum Button id, const char *caption)
{
    struct ButtonRect box = buttons[id];
    bool enabled = id != SCALE || ui->can_enlarge;
    bool focused = ui->focus == (int)id;
    uint32_t surface = id == TRY_INPUT ? accent : panel;
    if (ui->hover == (int)id && enabled)
        surface = id == TRY_INPUT ? 0xc8f5d7 : 0x354b40;
    if (!enabled)
        surface = 0x182421;

    if (focused)
        fill(ui, box.x - 3, BUTTON_Y - 3, box.width + 6, BUTTON_HEIGHT + 6, accent);
    fill(ui, box.x, BUTTON_Y, box.width, BUTTON_HEIGHT, border);
    fill(ui, box.x + 1, BUTTON_Y + 1, box.width - 2, BUTTON_HEIGHT - 2, surface);
    text(ui, SMALL, box.x + 13, BUTTON_Y + 25, box.x + box.width - 8,
         id == TRY_INPUT ? UI_BACKDROP : enabled ? foreground : muted, caption);
}

void ui_draw(struct Ui *ui)
{
    fill(ui, 0, 0, UI_WIDTH, UI_HEIGHT, 0x14201d);
    fill(ui, 0, 0, UI_WIDTH, 3, accent);
    text(ui, LABEL, 28, 38, 596, accent, "Gentoo Installer");
    text(ui, SMALL, 458, 37, 596, muted, "Wersja testowa 0.1");
    fill(ui, 28, 53, 568, 1, border);

    text(ui, TITLE, 28, 101, 596, foreground, "Test środowiska live");
    text(ui, BODY, 28, 130, 596, muted, "Sprawdź obraz, klawiaturę i mysz. Dyski nie są zmieniane.");

    fill(ui, 28, 151, 568, 145, border);
    fill(ui, 29, 152, 566, 143, panel);
    const char *labels[] = {"Grafika", "Jądro", "Rozruch", "Pamięć RAM"};
    const char *values[] = {ui->backend, ui->system, ui->boot, ui->memory};
    for (int row = 0; row < 4; ++row) {
        int y = 175 + row * 36;
        if (row)
            fill(ui, 44, y - 23, 535, 1, border);
        text(ui, SMALL, 44, y, 188, muted, labels[row]);
        text(ui, LABEL, 192, y, 580, foreground, values[row]);
    }

    text(ui, SMALL, 28, 323, 596, muted, ui->input);
    button(ui, TRY_INPUT, "Sprawdź wejście");
    button(ui, SCALE, ui->enlarged ? "Skala 125%" : "Skala 100%");
    button(ui, EXIT, "Zamknij");
}

static void activate(struct Ui *ui, int id, bool from_mouse)
{
    switch (id) {
    case TRY_INPUT:
        ui->input = from_mouse ? "Odebrano kliknięcie myszy." : "Odebrano sygnał z klawiatury.";
        break;
    case SCALE:
        if (ui->can_enlarge)
            ui->enlarged = !ui->enlarged;
        break;
    case EXIT:
        ui->quit = true;
        break;
    }
}

void ui_key(struct Ui *ui, enum UiKey key)
{
    switch (key) {
    case UI_NEXT:
    case UI_PREVIOUS: {
        int step = key == UI_NEXT ? 1 : BUTTON_COUNT - 1;
        do {
            ui->focus = (ui->focus + step) % BUTTON_COUNT;
        } while (ui->focus == SCALE && !ui->can_enlarge);
        break;
    }
    case UI_ACTIVATE:
        activate(ui, ui->focus, false);
        break;
    case UI_ESCAPE:
        ui->quit = true;
        break;
    }
}

void ui_pointer(struct Ui *ui, struct UiView view, int x, int y, bool click)
{
    x -= view.left;
    y -= view.top;
    ui->hover = -1;
    if (x < 0 || y < 0 || x >= view.width || y >= view.height)
        return;
    x = x * UI_WIDTH / view.width;
    y = y * UI_HEIGHT / view.height;
    if (y < BUTTON_Y || y >= BUTTON_Y + BUTTON_HEIGHT)
        return;

    for (int i = 0; i < BUTTON_COUNT; ++i) {
        struct ButtonRect box = buttons[i];
        if (x >= box.x && x < box.x + box.width && (i != SCALE || ui->can_enlarge)) {
            ui->hover = i;
            if (click) {
                ui->focus = i;
                activate(ui, i, true);
            }
            return;
        }
    }
}
