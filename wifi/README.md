# OnePlus 16 recovery WLAN MAC provider

This helper serves the WLAN MAC request over the recovery QRTR/QMI path. It accepts the art device identity, reads the fig_v2 or shared qca_cld MAC file, and falls back to a deterministic locally administered unicast address derived from the device serial. It writes no calibration, persist, Android configuration or partition data. A real DMS provider takes precedence.

The art CNSS2 module copies the six response bytes in their original order. The matching stock module was inspected at cnss_qmi_get_dms_mac: its 32-bit load/store followed by a 16-bit load/store preserves all six bytes. Infiniti reverses those bytes in its driver; that device-specific compensation must not be used on art. Cloud regression tests check the actual QMI TLV bytes, unicast addressing and all last-byte values.

The restored stock supplicant is a static ET_EXEC executable and runs directly. The recovery configuration enables PMF and both SAE password element methods, matching the existing infiniti configuration. Association and DHCP have been observed on art after these corrections; final cold-boot and browser checks remain separate acceptance steps.
