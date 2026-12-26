// libelf sait lire des sections compressées ; notre programme n'en a pas. Ces fonctions refusent toujours.
#include <stddef.h>
size_t ZSTD_compressStream2(void *a, void *b, void *c, int d) { return (size_t)-1; }
void *ZSTD_createCCtx(void) { return NULL; }
size_t ZSTD_freeCCtx(void *a) { return 0; }
size_t ZSTD_decompress(void *a, size_t b, const void *c, size_t d) { return (size_t)-1; }
unsigned ZSTD_isError(size_t a) { return 1; }
