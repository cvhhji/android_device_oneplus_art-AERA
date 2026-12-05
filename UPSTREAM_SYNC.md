# art 上游适配记录

核对日期：2026-12-05。设备树以 AERA-Recovery/android_device_oneplus_infiniti-AERA 的 f7fca594b38ed8f09ade2b655b1798a417c21858 为参考，适配 OnePlus 16 / art / PYB110。

移植范围包含 23ffb2e、4f01d64、96ae5ac、02c0170、f51dde1、4a36f2b、3974f33、f7fca59 的 sideload、音频隔离、充电 HAL、Root 模块筛选、EFISP、指纹认证、运行包压缩与 RAM 快照功能。Root、蜂窝数据和应用管理在设备配置中显式启用；Root 模块按本机 6.18 内核筛选。

核心锁定 1cabc50919d2587ba986f679f946f52963130fc1，vendor/recovery 锁定 0a060cf8c9d07961f3c468adb913b2997e7a390a。硬件文件来自已验证的本机原厂 B 槽和同版本系统，触摸、无线、图形、音频、KeyMint、Gatekeeper、Weaver 等使用 art 的接口及依赖，Skyward 源码仅作硬件参考。

构建产物与实机验收分别记录。源码适配和云端编译不能证明触摸、网络、指纹或数据解密已在 recovery 中通过；这些结论必须有新产物的设备日志支持。

解密启动先从已安装系统读取真实版本、SDK、codename 及安全补丁，再启动默认 KeyMint 与 StrongBox；所有必要接口注册后才报告 crypto.ready。OneKeyMint 的 ELF 已确认读取 SDK；本机实际为 37 / REL。prepdecrypt.vendor 保留为完整准备流程的入口，供原生 fastbootd 返回流程重新启动。

更新目录使用 art 独立的 GitHub/Gitee 仓库，共享签名插件另行使用既有插件源。硬件归档拆为三个小于 Gitee 单文件限制的分片，逐片及整包摘要均校验，拼接后的 279 个文件与原归档一致。Gitee 源码分支使用独立快照历史并记录准确 GitHub 源码 SHA 和逐文件摘要，保留已有分支历史。

压缩器的 bootstrap 依赖解析排除 vendor/art-abi 私有库目录：早期 init 与 ADB 使用 recovery 的系统 linker，OEM 服务在运行包解压后才使用私有 linker，不能因同名 libc 等库把两套 ABI 都留在未压缩的 bootstrap 中。

vendor ramdisk 的规则通过 Make eval 生成，MKBOOTFS 必须延迟到目标执行时展开，才能采用 recovery 片段专用压缩器。先前立即展开绕过压缩导致 90.9 MB 片段无法与原厂平台、16K 片段共存；修正后在云端运行最小 Make 验证，并在最终封装前保留真实编译产物。

第二轮压缩生效后片段仍超预算668352字节。将启动后才使用的sbin工具纳入运行包，同时保留init、shell、ADB、静态BusyBox及其早期依赖，重压缩节省1999045字节。基于已成功编译的云端checkpoint，逐项比较4107个运行文件的内容、权限、UID/GID和时间均一致；封装流程分别记录原生编译源码、run/job及封装源码，不重编已通过的原生二进制，不更改原厂其他片段。
