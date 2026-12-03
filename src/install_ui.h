#ifndef INSTALLER_INSTALL_UI_H
#define INSTALLER_INSTALL_UI_H

#include "hardware.h"
#include "i18n.h"
#include "model.h"
#include <gtk/gtk.h>

void install_dialog(GtkWindow *parent, const Translations *text,
                    const InstallConfig *config, const Disk *disk);

#endif
