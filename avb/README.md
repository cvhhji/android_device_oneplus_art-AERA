# art vendor_boot reference metadata

Reference components are stored in prebuilt/vendor_boot. They were extracted from the connected PYB110 device's B-slot vendor_boot image after its AVB hash descriptor was independently verified.

The 640-byte metadata payload has SHA-256 5ef0a2843a460103e3dc092fbb3e2f8f138dffa6c29fa63d64c4ce1ea49c4005. tools/art_vendor_boot.py preserves these exact bytes, every non-recovery fragment, DTB, bootconfig, fragment identities and board IDs.

The modified image is not OEM re-signed. The verification report records metadata preservation separately from the original image hash and from device boot validation. The original reference components are not a backup of user data.
