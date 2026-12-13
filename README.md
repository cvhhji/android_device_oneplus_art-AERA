# AERA Recovery Project for OnePlus 16

一加 16（`art`）的独立 AERA Recovery 设备树。基于 AERA 原生界面与功能，参考 infiniti 适配；Skyward 仅用于了解本机启动、触摸和无线等硬件实现。

| 项目 | 配置 |
| --- | --- |
| 机型 | OnePlus 16 / PYB110 / OP64E1L1 |
| 设备代号 | `art` |
| 平台 | Qualcomm SM8975 |
| 设备系统／内核 | Android 17 / Linux 6.18 / 4 KiB 页 |
| 屏幕／GPU | 1272 × 2772 / Adreno 850 v2 |
| 设备树分支 | `aera-art-17.0` |
| 恢复载体 | `vendor_boot`，96 MiB，header v4 |
| 恢复片段 | `vendor_boot/vendor_ramdisk/recovery.cpio` |
| 界面默认值 | 简体中文、北京时间、24 小时制 |

## 功能支持

- 原生 AERA 界面、HBP5 触摸、文件管理、带锁屏密码的数据解密。
- 默认 ADB 与 MTP 共存、ADB 旁载、Fastbootd、分区备份与还原。
- Wi-Fi、SIM 数据、振动、充电状态与指纹屏幕解锁。
- Adreno 850 浏览器图形适配，以及使用本机 PAL/AGM 路由的音频播放。
- Root 管理、EFISP、签名插件和在线更新。
- 原生 Adreno GPU 界面绘制与 120 Hz 显示；CPU 优先使用 `walt`，交互时短时提频，空闲后恢复原频率下限。

## 下载与更新

版本发布与更新记录见 [GitHub Releases](https://github.com/cvhhji/android_device_oneplus_art-AERA/releases)。本机的恢复环境封装在 `vendor_boot` 中，在线更新替换其中的 `recovery.cpio`。

已安装 AERA 时，在“检查更新”选择稳定版或每夜版，下载并安装。在线更新流程为：

1. 下载 `recovery.cpio` 和 `recovery.cpio.sig`，验证机型、签名、大小与 SHA-256。
2. 识别实际启动槽，读取并备份该槽当前的 `vendor_boot`。
3. 只替换恢复片段，保留其他 ramdisk、DTB、bootconfig 等组件。
4. 重新打包、校验并写回当前槽，再读取分区核对结果。

签名安装 ZIP 使用同一更新逻辑。无法确认槽位或校验失败时停止安装。原镜像备份位于内部存储 `AERA/Backups/vendor_boot/`。安装前关闭 SIM 数据连接，保留 Wi-Fi。

更新目录优先读取 [Gitee 镜像](https://gitee.com/zaomi/android_device_oneplus_art-AERA)，读取失败后回退 GitHub Release。稳定版与每夜版独立维护。

## 上游与致谢

- [AERA Recovery Project](https://github.com/AERA-Recovery)
- [上游 infiniti 设备树](https://github.com/AERA-Recovery/android_device_oneplus_infiniti-AERA)
- [本人的 infiniti 适配仓库](https://github.com/cvhhji/android_device_oneplus_infiniti-AERA)
- Skyward 设备参考及相关开源项目贡献者。
