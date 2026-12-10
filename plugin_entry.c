#include "plugin_abi.h"

#ifdef CPA_HEADROOM_PTHREAD_TLS
__attribute__((visibility("hidden"))) extern int cpa_headroom_pthread_tls_ready;
#endif

// On Intel Macs refuse to enter Go if the constructor could not reserve
// a private pthread key. CPA can then reject this library without crashing.
#ifdef _WIN32
__declspec(dllexport)
#endif
int cliproxy_plugin_init(cliproxy_host_api *host, cliproxy_plugin_api *plugin) {
#ifdef CPA_HEADROOM_PTHREAD_TLS
    if (!cpa_headroom_pthread_tls_ready) return 1;
#endif
    return cliproxyHeadroomInit(host, plugin);
}
