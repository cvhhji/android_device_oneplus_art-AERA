$(call inherit-product, $(SRC_TARGET_DIR)/product/base.mk)


$(call inherit-product, $(SRC_TARGET_DIR)/product/core_64_bit_only.mk)


$(call inherit-product, $(SRC_TARGET_DIR)/product/virtual_ab_ota/compression.mk)


$(call inherit-product, $(SRC_TARGET_DIR)/product/emulated_storage.mk)


$(call inherit-product, vendor/twrp/config/common.mk)


$(call inherit-product, $(SRC_TARGET_DIR)/product/full_base_telephony.mk)



$(call inherit-product, device/oneplus/art/device.mk)

PRODUCT_DEVICE := art
PRODUCT_NAME := twrp_art
PRODUCT_BRAND := oneplus
PRODUCT_MODEL := OnePlus 16
PRODUCT_MANUFACTURER := oneplus

PRODUCT_GMS_CLIENTID_BASE := android-oplus

PRODUCT_BUILD_PROP_OVERRIDES += \
    PRIVATE_BUILD_DESC="art-user 17 CP2A.260605.016 1795692043056 release-keys"

BUILD_FINGERPRINT := OnePlus/PYB110/OP64E1L1:17/CP2A.260605.016/C.545fbdf-2d227cf-2d27968:user/release-keys

PRODUCT_BUILD_BOOT_IMAGE := false
PRODUCT_BUILD_INIT_BOOT_IMAGE := false


AERA_STATUS_ICONS_ALIGN := center
