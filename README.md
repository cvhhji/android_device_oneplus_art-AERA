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
- CPU 默认使用 `walt`；120 Hz 显示、原生 Adreno 绘制与显示栅栏提交。
- 交互时大核短时提升到 3.1104 GHz、GPU 到 578 MHz，按本机频率表校验；停手后恢复原下限和线程亲和性。

此前版本已完成主界面、触摸、密码解密、MTP/ADB 共存、音频和 Fastbootd 等实机检查；指纹、备份还原及旁载也有单项验证记录。显示栅栏与短时频率策略已通过临时组件实测，连续拖动约 103–118 fps；完整镜像冷启动仍需单独验收，完整双卡网络矩阵等未完成项目不视为已验收。各版本结果见 [发布说明](https://github.com/cvhhji/android_device_oneplus_art-AERA/releases)。

## 下载与更新

从 [GitHub Releases](https://github.com/cvhhji/android_device_oneplus_art-AERA/releases) 获取完整 `vendor_boot` 镜像、签名安装 ZIP、`recovery.cpio`、签名与摘要。

一加 16 没有独立 `recovery` 分区。AERA 的恢复内容封装在 `vendor_boot` 内名为 `recovery`、类型为 2 的片段中；不能使用 `fastboot flash recovery` 安装。

已安装 AERA 时，在“检查更新”选择稳定版或每夜版，下载并安装。在线更新流程为：

1. 下载 `recovery.cpio` 和 `recovery.cpio.sig`，验证机型、签名、大小与 SHA-256。
2. 识别实际启动槽，读取并备份该槽当前的 `vendor_boot`。
3. 只替换恢复片段，保留其他 ramdisk、DTB、bootconfig 等组件。
4. 重新打包、校验并写回当前槽，再读取分区核对结果。

签名安装 ZIP 使用同一更新逻辑。无法确认槽位或校验失败时停止安装。原镜像备份位于内部存储 `AERA/Backups/vendor_boot/`。安装前关闭 SIM 数据连接，保留 Wi-Fi。

更新优先读取 Gitee 目录，失败后回退 GitHub 最新正式 Release 中的同名目录：

- [稳定版目录](https://github.com/cvhhji/android_device_oneplus_art-AERA/releases/latest/download/catalog.json)
- [每夜版目录](https://github.com/cvhhji/android_device_oneplus_art-AERA/releases/latest/download/catalog-nightly.json)

GitHub 无需额外的资产分支。Gitee 镜像仍使用自己的资产分支，下载失败后回退 GitHub Release。稳定与每夜目录独立维护，夜间测试包不会覆盖稳定通道。稳定通道如投放待验证构建，会在发布说明中明确标注。

## 构建与产物

使用 [GitHub Actions](https://github.com/cvhhji/android_device_oneplus_art-AERA/actions/workflows/build-aera.yml) 的 **Build AERA Recovery art** 工作流，推送 `aera-art-17.0` 的有效构建变更或手动运行。AERA 构建平台沿用上游 Android 16 分支，本机 OEM 服务和库按 Android 17 接口适配。

主要交付文件为：

- `AERA-art-aera-17.0-vendor_boot.img`
- `AERA-art-aera-17.0-recovery.zip`
- `recovery.cpio`、`recovery.cpio.sig` 和 `SHA256SUMS`。
- 稳定版与每夜版更新目录。

精确源码、依赖清单、构建属性和封装核验报告保留在 GitHub Actions 产物中。

编译、产物核验、通道发布和实机验收分别进行。发布标签始终指向实际编译源码，README 更新不会改变镜像来源。硬件依赖清单位于 `prebuilt/art-hardware.json`，共享签名插件沿用 infiniti 插件源。

## 上游与致谢

- [AERA Recovery Project](https://github.com/AERA-Recovery)
- [上游 infiniti 设备树](https://github.com/AERA-Recovery/android_device_oneplus_infiniti-AERA)
- [本人的 infiniti 适配仓库](https://github.com/cvhhji/android_device_oneplus_infiniti-AERA)
- Skyward 设备参考及相关开源项目贡献者。

本 README 参考上游的设备信息、硬件支持和构建结构，并按 art 的硬件与 `vendor_boot` 布局重新整理。
