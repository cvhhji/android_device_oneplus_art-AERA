ifeq ($(AERA_USE_EXTREME_COMPRESSION),1)
art_recovery_fragment := $(call intermediates-dir-for,PACKAGING,vendor_ramdisk_fragments)/recovery.cpio$(RAMDISK_EXT)
$(art_recovery_fragment): MKBOOTFS := bootable/recovery/runtime_compression/pack_ramdisk.py
$(art_recovery_fragment): \
    bootable/recovery/runtime_compression/pack_ramdisk.py \
    bootable/recovery/runtime_compression/aera-runtime-unpack.sh \
    bootable/recovery/runtime_compression/init.recovery.aera-runtime.rc \
    vendor/recovery/prebuilt/$(TARGET_ARCH)/busybox \
    prebuilts/build-tools/linux-x86/bin/xz
endif
