#include <ft2build.h>
#include FT_FREETYPE_H
#include <stdio.h>
#include <stdlib.h>
#include <uchar.h>

static const char32_t extra[] = U"ĄĆĘŁŃÓŚŹŻąćęłńóśźż–";
enum { ASCII_COUNT = 95, GLYPH_COUNT = ASCII_COUNT + sizeof extra / sizeof *extra - 1 };

static unsigned codepoint(unsigned index)
{
    return index < ASCII_COUNT ? index + 32 : extra[index - ASCII_COUNT];
}

static void glyph(FT_Face face, unsigned index)
{
    if (FT_Load_Char(face, codepoint(index), FT_LOAD_RENDER)) {
        fprintf(stderr, "Cannot draw glyph U+%04X\n", codepoint(index));
        exit(1);
    }
}

static void generate(FT_Face face, unsigned size, size_t index)
{
    if (FT_Set_Pixel_Sizes(face, 0, size)) {
        fprintf(stderr, "Cannot set font size to %u\n", size);
        exit(1);
    }

    size_t offset = 0;
    printf("static const struct Glyph glyphs_%zu[] = {\n", index);
    for (unsigned i = 0; i < GLYPH_COUNT; ++i) {
        glyph(face, i);
        FT_GlyphSlot slot = face->glyph;
        printf("    {%u, %zu, %u, %u, %d, %d, %ld},\n", codepoint(i), offset,
               slot->bitmap.width, slot->bitmap.rows, slot->bitmap_left,
               -slot->bitmap_top, (slot->advance.x + 32) / 64);
        offset += (size_t)slot->bitmap.width * slot->bitmap.rows;
    }
    printf("};\nstatic const unsigned char pixels_%zu[] = {\n", index);
    unsigned column = 0;
    for (unsigned i = 0; i < GLYPH_COUNT; ++i) {
        glyph(face, i);
        FT_Bitmap *bitmap = &face->glyph->bitmap;
        for (unsigned y = 0; y < bitmap->rows; ++y) {
            const unsigned char *row = bitmap->buffer + (long)y * bitmap->pitch;
            for (unsigned x = 0; x < bitmap->width; ++x) {
                if (column == 0)
                    printf("    ");
                printf("%u,", row[x]);
                column = (column + 1) % 24;
                putchar(column == 0 ? '\n' : ' ');
            }
        }
    }
    if (column)
        putchar('\n');
    puts("};");
}

int main(int argc, char **argv)
{
    FT_Library library;
    FT_Face regular, bold;
    if (argc != 3 || FT_Init_FreeType(&library) ||
        FT_New_Face(library, argv[1], 0, &regular) ||
        FT_New_Face(library, argv[2], 0, &bold)) {
        fprintf(stderr, "Usage: rasterize REGULAR.ttf BOLD.ttf\n");
        return 1;
    }
    generate(regular, 15, 0);
    generate(regular, 18, 1);
    generate(bold, 18, 2);
    generate(bold, 34, 3);
    generate(regular, 19, 4);
    generate(regular, 23, 5);
    generate(bold, 23, 6);
    generate(bold, 43, 7);
    puts("static const struct Font fonts[] = {");
    for (unsigned i = 0; i < 8; ++i)
        printf("    {glyphs_%u, sizeof glyphs_%u / sizeof *glyphs_%u, pixels_%u},\n", i, i, i, i);
    puts("};");
    FT_Done_Face(bold);
    FT_Done_Face(regular);
    FT_Done_FreeType(library);
    return ferror(stdout) ? 1 : 0;
}
