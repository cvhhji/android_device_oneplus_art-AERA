# art 上游适配记录

核对日期：2026-12-05。设备树以 AERA-Recovery/android_device_oneplus_infiniti-AERA 的 f7fca594b38ed8f09ade2b655b1798a417c21858 为参考，适配 OnePlus 16 / art / PYB110。

移植范围包含 23ffb2e、4f01d64、96ae5ac、02c0170、f51dde1、4a36f2b、3974f33、f7fca59 的 sideload、音频隔离、充电 HAL、Root 模块筛选、EFISP、指纹认证、运行包压缩与 RAM 快照功能。Root、蜂窝数据和应用管理在设备配置中显式启用；Root 模块按本机 6.18 内核筛选。

核心锁定 1cabc50919d2587ba986f679f946f52963130fc1，vendor/recovery 锁定 0a060cf8c9d07961f3c468adb913b2997e7a390a。硬件文件来自已验证的本机原厂 B 槽和同版本系统，触摸、无线、图形、音频、KeyMint、Gatekeeper、Weaver 等使用 art 的接口及依赖，Skyward 源码仅作硬件参考。

构建产物与实机验收分别记录。源码适配和云端编译不能证明触摸、网络、指纹或数据解密已在 recovery 中通过；这些结论必须有新产物的设备日志支持。

解密启动先从已安装系统读取真实版本、SDK、codename 及安全补丁，再启动默认 KeyMint 与 StrongBox；所有必要接口注册后才报告 crypto.ready。OneKeyMint 的 ELF 已确认读取 SDK；本机实际为 37 / REL。prepdecrypt.vendor 保留为完整准备流程的入口，供原生 fastbootd 返回流程重新启动。

2026-12-05 首次上机修正：准备脚本直接只读挂载当前槽的 system/vendor 读取真实属性，取消对尚未由解密流程设置的 ro.crypto.type 的依赖。keystore2 与 OMAPI 改由完整准备流程启动；打包移除与 OEM 声明冲突的自动生成 OMAPI、supplicant fragments。UFS BSG 节点按 OEM RPMB 库实际访问的 /dev 路径生成，并设置对应服务用户权限。触摸补入 TensorFlow 依赖及算法库目录，图形分配器补入动态 snapalloc 实现。

温控保护从平台准备完成时启动，避免加密服务失败或等待用户密码时缺少温控；现有阈值和限频策略不变。调试日志曾记录 cpu-0-0 为 99℃，该读数尚不能单独证明自动重启原因。

6.18 内核日志已确认 sysfs 固件回退路径遭 SELinux firmware_load 拒绝。锁定的 system/sepolicy 尚未定义该权限，按 [AOSP Android 16 QPR2 kernel policy](https://android.googlesource.com/platform/system/sepolicy/+/refs/heads/android16-qpr2-release/private/kernel.te) 补入 system 类的 firmware_load 及 kernel 自身的对应允许规则，维持 SELinux Enforcing。该改动针对固件加载；自动重启是否与此相关仍需冷启动日志验证。

当前实机证据分别记录：主界面可进入；上述内存修正后用户确认触摸正常，原生 KeyMint v5、StrongBox 与共享密钥协商成功。受锁屏凭据保护的内部存储、WiFi 及其余功能仍需新产物冷启动验收；调试过程中发生的自动重启也尚未完成定位，不能据此发布 art 为功能完整的可用版本。

完整冷启动进一步确认：触摸已不依赖内存修正。模块就绪事件之后，原生分区处理仍会临时挂载原厂 vendor/odm 并读取属性，该窗口会遮住私有 HAL 与准备脚本；不能从模块事件异步启动解密。准备入口移到原生 Decrypt_Data 的就绪等待之前，此时临时挂载已卸载；仍等待真实共享密钥协商成功，保留启动准备日志，不在失败时伪造解密状态。

恢复原厂的 supplicant 是无动态依赖的 ET_EXEC，必须由内核直接执行，不能交给私有 Android 动态链接器。运行日志曾明确报 unexpected e_type: 2；修正后服务持续运行并创建 wlan0 控制套接字，网络连接仍需界面操作验收。

对照 infiniti 补齐 PMF 与 SAE PWE 配置后，art 已实际关联并取得 DHCP 地址，用户确认可以连接；网页尚待验证。art 原厂 CNSS2 的 MAC 拷贝没有 infiniti 的倒序行为，MAC helper 改为 art 身份和正常字节顺序，并增加云端 QMI 编码回归检查。

音频运行包采用现有 ELF 依赖闭包收集功能，去掉无关的相机库和整棵固件目录，避免跨 APEX 或 persist 的符号链接阻断准备。实际 RAM 采集已通过，ADSP 可运行；声卡尚未注册，补入原厂存在的音频机器驱动、编解码器及 FastRPC 模块，由模块依赖表解析加载。

SIM 已记录到 modem 启动成功、数据服务发现失败；只读 QRTR 服务探针与服务清单日志用于下一轮确认真实实例和时序，不能据编译成功宣称 SIM 可用。MTP 调试日志记录到恢复进程重新加载后触发原有崩溃保护而关闭 MTP，需在修正解密启动顺序后的冷启动里重新验收。

USB 配置还需等待 MTP FunctionFS 描述符就绪：原生 Enable_MTP 先切换配置、再启动 MTP 进程，不能仅凭 ADB 就绪就绑定包含 MTP 的 gadget。MTP 与 MTP/ADB 组合现均等待 sys.usb.ffs.mtp.ready，配置清空时先解绑 UDC，再移除函数链接。该修正需后续实际 USB 文件传输验收。

更新目录使用 art 独立的 GitHub/Gitee 仓库，共享签名插件另行使用既有插件源。硬件归档拆为三个小于 Gitee 单文件限制的分片，逐片及整包摘要均校验，拼接后的 279 个文件与原归档一致。Gitee 源码分支使用独立快照历史并记录准确 GitHub 源码 SHA 和逐文件摘要，保留已有分支历史。

压缩器的 bootstrap 依赖解析排除 vendor/art-abi 私有库目录：早期 init 与 ADB 使用 recovery 的系统 linker，OEM 服务在运行包解压后才使用私有 linker，不能因同名 libc 等库把两套 ABI 都留在未压缩的 bootstrap 中。

vendor ramdisk 的规则通过 Make eval 生成，MKBOOTFS 必须延迟到目标执行时展开，才能采用 recovery 片段专用压缩器。先前立即展开绕过压缩导致 90.9 MB 片段无法与原厂平台、16K 片段共存；修正后在云端运行最小 Make 验证，并在最终封装前保留真实编译产物。

第二轮压缩生效后片段仍超预算668352字节。将启动后才使用的sbin工具纳入运行包，同时保留init、shell、ADB、静态BusyBox及其早期依赖，重压缩节省1999045字节。基于已成功编译的云端checkpoint，逐项比较4107个运行文件的内容、权限、UID/GID和时间均一致；封装流程分别记录原生编译源码、run/job及封装源码，不重编已通过的原生二进制，不更改原厂其他片段。
