#ifndef INSTALLER_SANDBOX_H
#define INSTALLER_SANDBOX_H

#include <stdbool.h>

/* Call once, in the main thread, before opening a display or starting threads.
 * A false result makes startup fatal. errno reports the reason. */
bool sandbox_enter(void);

/* For the framebuffer child after dropping privileges and explicitly
 * auditing every inherited descriptor. Existing descriptors stay open. */
bool sandbox_lock_access(void);

#endif
