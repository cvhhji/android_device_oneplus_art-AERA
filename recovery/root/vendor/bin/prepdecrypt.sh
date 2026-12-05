#!/system/bin/sh
set -eu
PATH=/system/bin:/sbin
export PATH
setprop vendor.aera.art.props_ready 0
suffix=$(getprop ro.boot.slot_suffix)
case "$suffix" in
    _a|_b) ;;
    *) exit 1 ;;
esac
attempt=0
while [ ! -b "/dev/block/mapper/system$suffix" ] || [ ! -b "/dev/block/mapper/vendor$suffix" ]; do
    attempt=$((attempt + 1))
    [ "$attempt" -lt 100 ] || exit 1
    sleep 0.1
done
temporary=/tmp/aera-installed-props-$$
system_mounted=0
vendor_mounted=0
cleanup() {
    result=$?
    trap - EXIT
    if [ "$system_mounted" = 1 ]; then
        umount "$temporary/system" || result=1
    fi
    if [ "$vendor_mounted" = 1 ]; then
        umount "$temporary/vendor" || result=1
    fi
    rmdir "$temporary/system" "$temporary/vendor" "$temporary" 2>/dev/null || true
    if [ "$result" = 0 ]; then
        setprop vendor.aera.art.props_ready 1
    else
        setprop vendor.aera.art.props_ready failed
    fi
    exit "$result"
}
trap cleanup EXIT
mkdir "$temporary" "$temporary/system" "$temporary/vendor"
mount -o ro "/dev/block/mapper/vendor$suffix" "$temporary/vendor"
vendor_mounted=1
mount -o ro "/dev/block/mapper/system$suffix" "$temporary/system"
system_mounted=1
vendor_properties=$temporary/vendor/build.prop
system_properties=$temporary/system/system/build.prop
[ -f "$system_properties" ] || system_properties=$temporary/system/build.prop
[ -f "$vendor_properties" ] && [ -f "$system_properties" ]
property_value() {
    awk -F= -v wanted="$2" '$1 == wanted {sub(/^[^=]*=/, ""); sub(/\r$/, ""); print; exit}' "$1"
}
set_property() {
    name=$1
    value=$2
    [ -n "$value" ]
    /system/bin/resetprop "$name" "$value"
    [ "$(getprop "$name")" = "$value" ]
}
for name in ro.product.first_api_level ro.board.first_api_level ro.board.api_level; do
    value=$(property_value "$vendor_properties" "$name")
    case "$value" in
        ''|*[!0-9]*) exit 1 ;;
    esac
    set_property "$name" "$value"
done
vendor_api=$(property_value "$vendor_properties" ro.vendor.api_level)
[ -n "$vendor_api" ] || vendor_api=$(getprop ro.board.api_level)
case "$vendor_api" in
    ''|*[!0-9]*) exit 1 ;;
esac
set_property ro.vendor.api_level "$vendor_api"
sdk=$(property_value "$system_properties" ro.build.version.sdk)
case "$sdk" in
    ''|*[!0-9]*) exit 1 ;;
esac
[ "$sdk" -ge 34 ]
set_property ro.build.version.sdk "$sdk"
release=$(property_value "$system_properties" ro.build.version.release)
printf '%s\n' "$release" | grep -Eq '^[0-9]+([.][0-9]+){0,2}$'
set_property ro.build.version.release "$release"
codename=$(property_value "$system_properties" ro.build.version.codename)
[ -n "$codename" ]
set_property ro.build.version.codename "$codename"
system_patch=$(property_value "$system_properties" ro.build.version.security_patch)
vendor_patch=$(property_value "$vendor_properties" ro.vendor.build.security_patch)
for patch in "$system_patch" "$vendor_patch"; do
    printf '%s\n' "$patch" | grep -Eq '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
    [ "$patch" != 2099-12-31 ]
done
set_property ro.build.version.security_patch "$system_patch"
set_property ro.vendor.build.security_patch "$vendor_patch"
printf 'AERA: installed security properties read from the active system and vendor.\n'
