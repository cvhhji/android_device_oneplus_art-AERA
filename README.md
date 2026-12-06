# OnePlus 16 AERA Recovery

这是 OnePlus 16 的独立 AERA 设备树仓库，目标是完整 AERA 原生 recovery。Skyward 仅用于核对设备启动、触摸和 WiFi 实现。

| 项目 | 配置 |
|---|---|
| 分支 | aera-art-17.0 |
| 机型 | OnePlus 16 / PYB110 / OP64E1L1 |
| 平台 | art / SM8975 |
| 内核 | Android 17 / 6.18 / 4 KiB 页 |
| 屏幕 | 1272 × 2772 |
| GPU | Adreno 850 v2 |
| recovery 载体 | 96 MiB vendor_boot，header v4 的 recovery ramdisk |
| 触摸 | HBP 内核模块及 HBP5 HAL |
| WiFi | 实机 qca_cld3_fig_v2，CNSS2 |
| 加密 | ext4 metadata、F2FS data、fscrypt v2、wrappedkey_v0 |

AERA 的构建平台仍为上游 Android 16 分支。17.0 是产物名称，设备本身运行 Android 17。运行时的 OEM 服务和库来自该机型，使用独立的 Android 17 linker 和库目录。

功能范围包括原生界面、中文、文件管理、加密数据访问、分区备份恢复、ADB/MTP/sideload、fastbootd、WiFi、移动网络、音频、图形、振动、充电、指纹屏幕解锁、Root 管理、EFISP 和签名插件。每项功能的源码适配、云端构建、打包校验和实机验收分别记录，不能用编译成功代替实机结果。

## 构建与产物

推送本分支会触发 GitHub Actions 的 Build AERA Recovery art。流程同步精确 revision 的 AERA 核心和依赖，编译 AERA，生成 vendor_boot 镜像及签名安装 ZIP，并保存摘要和核验报告。先核验 Actions artifact，再发布 Release 和镜像更新通道。

运行包使用早期解压器支持的 64 MiB LZMA2 字典，GPU 库、Root 提供者和静态资源随其他运行文件压缩。封装固定 XZ 5.8.4 的官方源码与摘要，避免不同宿主编码器导致空间结果变化。init、ADB、shell、ueventd、静态 BusyBox 及其早期依赖直接保留；在 init 阶段启动的日志和 Binder 服务在 early-init 解压后可用。原生编译完成而最终封装失败时，独立封装流程可复用精确编译产物，逐文件验证内容、权限、归属及时间戳不变，再重新签名交付。

GitHub 主仓库为 cvhhji/android_device_oneplus_art-AERA，Gitee 镜像为 zaomi/android_device_oneplus_art-AERA。稳定与夜间目录分别为 aera-recovery-assets 分支的 catalog.json、catalog-nightly.json。原生更新下载 recovery.cpio 和 recovery.cpio.sig，Gitee 分片在下载后自动重组，GitHub Release 提供完整载荷和备用地址。下载保留 TLS、机型匹配、签名和 SHA-256 校验。共享签名插件继续使用现有 infiniti 插件源。

更新目录优先读取 GitHub 的独立 aera-recovery-assets 分支，Gitee 同名目录作为备用。GitHub 通道使用已发布 Release 的完整 CPIO 和签名，Gitee 直传尚未完成时也能正常使用。没有已验收发布版本时，目录明确保持空机型列表；新版本通过验收并发布资产后，使用 tools/publish_update_catalog.py 普通快进更新目录。

冷启动在安全服务前同步准备当前槽固件 RAM 快照和 persist 只读挂载，读取本机 ATS2 与 RTC 校正时间。ADB 随 recovery 启动，成功解密存储后默认同时启用 MTP，使用 18d1:4ee2 复合接口；用户可在当前会话手动关闭。

art 源码不重复保存共享插件下载包；构建和运行时按签名插件源获取。

浏览器使用 KGSL GPU 接口，解密后从当前系统加载 msm_kgsl.ko，并沿用原厂节点权限。独立的 Build art browser GPU runtime 工作流在 ARM64 Alpine 中编译固定 Mesa 源码 406c855703729224ee9eb2cbe9334f687167f99d，只生成 KGSL Turnip 驱动，避免带入桌面窗口系统依赖。Adreno 850 的 SFU repeat 修正参考 [Droid-Deck/Drivers #8](https://github.com/Droid-Deck/Drivers/pull/8)，仅作用于本机芯片 ID。设备驱动随镜像分发，沙箱核验文件归属、权限、长度及固定 SHA-256 后只读挂载到浏览器。浏览器插件继续按原签名和完整载荷摘要验证，插件安装包不作修改。工作流同时生成 GPU 初始化、命令提交和向量计算诊断程序；这些结果与浏览器实际网页验收分别记录。

本机芯片的默认 GMEM 绘制会使网页几何变形，驱动为该芯片选择系统内存渲染。实机离屏诊断使用完整尺寸的索引纹理矩形、矩阵和像素回读核对结果；图形诊断与实际浏览器页面各自验收。

音频使用当前系统的 PAL、AGM 及动态播放插件，设备配置声明完整依赖并保留 ODM 原始路由文件路径。原生快照程序逐文件核对后，媒体播放器已在实机播放三次提示音。独立封装流程可选择加入这份已验证的音频配置：只允许新增指定插件根与三个 ODM 路由绑定，记录配置前后摘要、原生编译提交和配置提交，其他运行文件及其权限、归属、时间戳均保持一致。

CPU 的 policy0、policy3、policy6 默认使用本机内核提供的 walt 调速器，在 init 阶段设置。独立封装也支持加入同样的三个默认值；封装检查拒绝任何额外频率、服务或启动规则变更。

首次刷入可使用完整 vendor_boot.img。后续原生更新和安装 ZIP 都读取当前启动槽的 vendor_boot，备份后只替换名为 recovery、类型为 2 的恢复片段，再打包并校验写回结果。当前镜像的其他片段、DTB、bootconfig、ramdisk 名称及 board ID 均保留；无法确定槽位、签名不符或片段超过空间预算时停止。原镜像备份保存在内部存储 AERA/Backups/vendor_boot。

## 上游同步

已审查设备树上游 351efa7 之后至 f7fca59 的八个提交。infiniti 的独立 recovery 分区、6.12 模块、SM8850 驱动及机型路径按 art 硬件重新适配。运行包压缩额外覆盖 vendor_boot 的 recovery 片段；Root 模块筛选为 6.18；启动器检查选择 UEFI 分区。

硬件依赖清单位于 prebuilt/art-hardware.json。OEM 二进制、固件和校验依据与设备型号绑定，不能作为其他机型的通用包。
