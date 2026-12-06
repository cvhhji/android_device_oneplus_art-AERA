LOCAL_PATH := device/oneplus/art


BOARD_SHIPPING_API_LEVEL := 34
PRODUCT_SHIPPING_API_LEVEL := 34
PRODUCT_TARGET_VNDK_VERSION := 34


PRODUCT_USE_DYNAMIC_PARTITIONS := true

PRODUCT_PACKAGES += \
    aera-audio-bridge \
    aera-audio-service \
    aera-browser-jail \
    aera-cellular-provider \
    aera-gpu-probe \
    aera-art-wlan-mac \
    aera-vendorboot-update \
    bootctl \
    curl \
    service \
    lpflash \
    lpmake \
    lpunpack \
    aera_thermal_guard




PRODUCT_VENDOR_PROPERTIES += \
    ro.board.platform=art \
    ro.hardware.egl=adreno


PRODUCT_EXTRA_RECOVERY_KEYS += \
	$(LOCAL_PATH)/security/local_OTA \
	$(LOCAL_PATH)/security/special_OTA


PRODUCT_SOONG_NAMESPACES += $(LOCAL_PATH)


PRODUCT_COPY_FILES += \
    $(LOCAL_PATH)/network/cacert.pem:recovery/root/system/etc/security/aera-cacert.pem

PRODUCT_COPY_FILES += \
    $(LOCAL_PATH)/prebuilt/art-browser-gpu/turnip.bin:recovery/root/system/etc/aera-browser-gpu/turnip.bin \
    $(LOCAL_PATH)/prebuilt/art-browser-gpu/MESA_LICENSE.rst:recovery/root/system/etc/aera-browser-gpu/LICENSE


$(call inherit-product, $(LOCAL_PATH)/aera_art.mk)
