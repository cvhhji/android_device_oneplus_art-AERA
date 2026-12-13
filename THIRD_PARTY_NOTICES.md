# Source copyright and license notices

The notices below were retained from the source files when code comments were removed. Existing standalone license files continue to apply.

## Android.bp

Copyright (C) 2025 The Android Open Source Project

Copyright (C) 2025 SebaUbuntu's TWRP device tree generator

SPDX-License-Identifier: Apache-2.0

## Android.mk

Copyright (C) 2025 The Android Open Source Project

Copyright (C) 2025 SebaUbuntu's TWRP device tree generator

SPDX-License-Identifier: Apache-2.0

## AndroidProducts.mk

Copyright (C) 2025 The Android Open Source Project

Copyright (C) 2025 SebaUbuntu's TWRP device tree generator

SPDX-License-Identifier: Apache-2.0

Copyright (C) 2024 The OrangeFox Recovery Project

SPDX-License-Identifier: GPL-3.0-or-later

## BoardConfig.mk

Copyright (C) 2025 The Android Open Source Project

Copyright (C) 2025 SebaUbuntu's TWRP device tree generator

SPDX-License-Identifier: Apache-2.0

Copyright (C) 2024-2025 The OrangeFox Recovery Project

SPDX-License-Identifier: GPL-3.0-or-later

## aera_art.mk

Copyright (C) 2025 The OrangeFox Recovery Project

## audio/Android.bp

Copyright (C) 2026 AERA Recovery Project contributors

SPDX-License-Identifier: Apache-2.0

## audio/aera_agm_service.c

Copyright (C) 2026 AERA Recovery Project contributors
SPDX-License-Identifier: Apache-2.0
Small recovery-side host for Qualcomm's device-matched AGM implementation.
The proprietary implementation is supplied by the installed-runtime view,
either partition-backed or copied to RAM. Plugins never receive /dev/snd
or partition access.

## audio/aera_audio_bridge.cpp

Copyright (C) 2026 AERA Recovery Project contributors
SPDX-License-Identifier: Apache-2.0
Narrow plugin-to-AGM PCM bridge for Infiniti / OnePlus 15 recovery. Untrusted
plugins never receive access to ALSA, Binder, stock partitions, or this
process. Only the dedicated browser and media UIDs may connect and send
fixed-format audio over one abstract local socket.

## device.mk

Copyright (C) 2025 The Android Open Source Project

Copyright (C) 2025 SebaUbuntu's TWRP device tree generator

SPDX-License-Identifier: Apache-2.0

Copyright (C) 2024 The OrangeFox Recovery Project

SPDX-License-Identifier: GPL-3.0-or-later

## gpu/egl_probe.cpp

Copyright (C) 2026 AERA Recovery Project contributors
SPDX-License-Identifier: Apache-2.0

## mobile_data/daemon.cpp

SPDX-License-Identifier: Apache-2.0 */

## mobile_data/modem_features.hpp

SPDX-License-Identifier: Apache-2.0 */

## mobile_data/operator_name.hpp

SPDX-License-Identifier: Apache-2.0 */

## mobile_data/qmi.hpp

SPDX-License-Identifier: Apache-2.0 */

## mobile_data/readonly-guard.c

SPDX-License-Identifier: Apache-2.0 */

## mobile_data/registration.hpp

SPDX-License-Identifier: Apache-2.0 */

## mobile_data/sharedmem-uio.c

SPDX-License-Identifier: BSD-3-Clause */

## mobile_data/sim.hpp

SPDX-License-Identifier: Apache-2.0 */

## mobile_data/translate-safe.c

SPDX-License-Identifier: Apache-2.0 */

## thermalguard/ThermalGuard.cpp

Copyright (C) 2026 The OrangeFox Recovery Project
SPDX-License-Identifier: GPL-3.0-or-later

## tools/aera_https_download.hpp

SPDX-License-Identifier: Apache-2.0

## tools/aera_network_fallback.hpp

SPDX-License-Identifier: Apache-2.0

## twrp_art.mk

Copyright (C) 2025 The Android Open Source Project

Copyright (C) 2025 SebaUbuntu's TWRP device tree generator

SPDX-License-Identifier: Apache-2.0

Copyright (C) 2024 The OrangeFox Recovery Project

SPDX-License-Identifier: GPL-3.0-or-later

## vendorsetup.sh

Copyright (C) 2020-2025 The OrangeFox Recovery Project

## wifi/Android.bp

Copyright (C) 2026 AERA Recovery Project contributors

SPDX-License-Identifier: Apache-2.0

## wifi/aera_wlan_mac.c

Copyright (C) 2026 AERA Recovery Project contributors

SPDX-License-Identifier: Apache-2.0

## wifi/qrtr/lib/qmi.c

Copyright (c) 2017, The Linux Foundation. All rights reserved.
Copyright (C) 2017-2018 Linaro Ltd.
Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are
met:
* Redistributions of source code must retain the above copyright
  notice, this list of conditions and the following disclaimer.
* Redistributions in binary form must reproduce the above
  copyright notice, this list of conditions and the following
  disclaimer in the documentation and/or other materials provided
  with the distribution.
* Neither the name of The Linux Foundation nor the names of its
  contributors may be used to endorse or promote products derived
  from this software without specific prior written permission.
THIS SOFTWARE IS PROVIDED "AS IS" AND ANY EXPRESS OR IMPLIED
WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED WARRANTIES OF
MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NON-INFRINGEMENT
ARE DISCLAIMED.  IN NO EVENT SHALL THE COPYRIGHT OWNER OR CONTRIBUTORS
BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR
CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF
SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR PROFITS; OR
BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF LIABILITY,
WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING NEGLIGENCE
OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS SOFTWARE, EVEN
IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.

## wifi/tests/mac_test.c

Copyright (C) 2026 AERA Recovery Project contributors

SPDX-License-Identifier: Apache-2.0
# Historical A850 texture query validation patch

The removed experimental build patch adapted the A850 query-destination fix by
DeadmanDog from Droid-Deck/Drivers, commit
`7f25d01c9ff4bf38e20e58768308a2e6d7267452`,
`patches/scripts/apply_a850_tex_query_half.py`.
The original script is distributed under GPL-3.0-only. Its license text is
preserved in `tools/licenses/DroidDeck-GPL-3.0.txt`. The historical adaptation
remains available in Git history. Mesa retains its own license.
