# mise 运行时反馈改进任务树

目标：提供可信的下载反馈、只读磁盘详情及准确的缓存/加速说明，保持现有安装、
取消、校验、选盘和固定版本规则。最多执行三轮“实现／检查／修正”，通过后停止。

## 范围及验收

- [x] T1 下载反馈：源站与 ks-cli 统一读取目标文件的实际字节；已知总量显示当前文件
  百分比，未知总量显示不确定态；速度标为平均速度。多产物分别显示，不伪造整体百分比。
  校验阶段明确区分；取消、失败、中断、完成后不保留活动进度。观测失败不能使安装失败，
  不修改进程管理，不持续写入持久任务状态，不更改 SHA256 校验。
- [x] T2 存储详情：各候选目录显示挂载点、文件系统、容量、可用空间及推荐原因。
  保留候选顺序及 QuickStart 配置优先；坏盘读取逐项容错，旧后端仍可仅展示路径。
  不增加根分区回退，不自动切盘，不改变设置事务。
- [x] T3 缓存及加速说明：区分安装包缓存与各用户的工具缓存，说明清理范围与实际加速覆盖。
  不新增镜像设置、不改用户生态配置、不增加运行时。
- [x] T4 验证：后端观测及存储测试、现有契约回归、前端类型/单元测试、正式构建、
  浏览器展示/兼容/只读/取消/失败状态/移动端检查。记录本地验证与真实设备验证的区别。
- [x] T5 交付：从 hub 源码构建，同步至 actions，更新实际包及元数据 release，
  核对同步内容，保留此前 runtime-installer 删除与用户其他改动。

不包含：自定义镜像、自动回退、Bun/Deno/LuaJIT/PHP。原计划不包含设备部署；
用户后续明确授权 `ssh root@192.168.30.7` 后，增加下方 x86_64 实机验收。

## 检查记录

第 1 轮：后端、正式构建及页面场景通过；新增生产服务测试遇到 Node 直接擦除
TypeScript 时不支持现有构造参数属性。测试命令启用 Node 内置类型转换，无新增依赖。

第 2 轮：65 项前端测试、类型检查、52 项 Lua 契约检查、10 项存储检查、
下载和公开状态检查通过。Lua 5.1 语法检查覆盖 24 个文件，依赖下限检查覆盖 13 项。
浏览器 7 项场景通过，覆盖已知/未知总量、平均速度、校验、取消、失败阶段、
磁盘/缓存信息、旧后端兼容、只读权限与桌面/320px/390px 明暗主题。
额外补齐并验证了文件切换时丢弃混合采样、不完整文件系统统计降级显示。
60 项源码、元数据、构建输出及生产模块图一致性检查通过。第三轮未启用。

## 交付结果与边界

- `mise-runtime` release 4 → 5；`luci-app-mise` release 2 → 3；
  `app-meta-mise` release 7 → 8，hub、actions 和元数据仓库按实际映射同步。
- 保留之前删除的 `luci-app-runtime-installer`，未引入新运行时或镜像回退策略。
- 下载信息为单个文件的实际目标字节与自本文件启动后的平均速度。
  catalog 没有总量时不显示百分比；下载器尚未写入目标文件时显示等待。
  每个文件重新计数，不推算整体安装完成度；校验、提交仍由原逻辑决定。
- 新接口字段均为可选，旧前端可忽略，新前端在旧后端上降级为路径/阶段展示。
- 浏览器使用正式构建配合本地 fixture HTTP 后端；Lua 观测测试使用系统适配器。
  已有本地 wrap/CPython 检查也已运行。上述结果不代表真实路由器验收。
- 本地验收阶段尚未部署到设备；后续授权的 x86_64 实机验收结果见下文。
  仍未构建 IPK/APK，未发布软件包。

## 可复查证据

- [汇总与同步校验](../evidence/mise-feedback-20261222/verification.json)
- [后端检查明细](../evidence/mise-feedback-20261222/backend-checks.json)
- [浏览器检查明细](../evidence/mise-feedback-20261222/feedback-browser.json)
- 截图按仓库忽略规则保留本地，不随提交上传；检查结论保存在上述 JSON 中。

主要复查命令（从 `istoreos-app-hub` 根目录执行）：

```sh
lua apps/mise/tests/download-feedback.lua apps/mise/mise-runtime/files/lib
lua apps/mise/tests/status-feedback.lua apps/mise/mise-runtime/files/lib
lua apps/mise/tests/storage-paths.lua apps/mise/mise-runtime/files/lib
lua apps/mise/tests/contract.lua apps/mise/mise-runtime/files/lib/contract.lua
/var/cache/build-cache/run.sh -- npm --prefix apps/mise/web run typecheck
/var/cache/build-cache/run.sh -- npm --prefix apps/mise/web test
/var/cache/build-cache/run.sh -- bash apps/mise/tools/build-web.sh
/var/cache/build-cache/run.sh -- env MISE_FEEDBACK_EVIDENCE="$PWD/docs/evidence/mise-feedback-20261222" node apps/mise/web/tests/feedback.browser.mjs
```


## 后续授权：x86_64 实机验收（2026-12-22）

- [x] T6 在用户明确授权的 `192.168.30.7` 上检查、备份、直部署六个变更文件，
  校验设备字节与源码一致；未改包数据库，未改其他应用。
- [x] T7 实际 curl 源站下载 66,936,659 字节、实际 ks-cli 下载 70,680,823 字节，
  两者 SHA256 均通过。测试进程内对 curl 限速，采到 21 个平均速度样本；
  不修改生产下载参数或设备全局网络设置。
- [x] T8 真实 LuCI 显示字节、百分比、平均速度，页面取消后清理子进程记录、临时目录和锁；
  测试仓库内受控缓存异常正确显示完整性错误及失败阶段。
- [x] T9 通过正式页面完成 Go 1.27.4 安装与能力探测，专属 wrap 实际输出
  `go version go1.27.4 linux/amd64`；存储详情、缓存说明、只读会话、
  1360/390/320px 明暗主题场景通过。
- [x] T10 恢复原 `/etc/config/mise` 字节及运行时路由，移除测试运行时、下载缓存和临时目录；
  无残留锁，销毁临时登录会话。代码保留在设备，设备私有目录保留备份和测试记录。

本轮实机验收没有发现需要修改生产代码的问题。仍未验证 ARM64，也未验证 IPK/APK 包安装升级。
未执行物理拔盘或卸载用户数据盘。

[实机汇总、清理结果与回滚命令](../evidence/mise-feedback-20261222/device-x86_64/summary.json) ·
[真实浏览器检查](../evidence/mise-feedback-20261222/device-x86_64/real-browser.json)。
真实下载与移动端截图保留在本地同一证据目录，按仓库忽略规则不提交。

## 双仓库提交核对

`apps/mise/{mise,mise-runtime,luci-app-mise}` 与 `openwrt-app-actions` 的
`applications/{mise,mise-runtime,luci-app-mise}` 按文件集合、SHA256、可执行标记
及符号链接目标逐项核对，57 个文件完全一致。旧 runtime-installer 包在两端均无源码。
前端源码与设备测试脚本由 hub 持有，actions 持有对应可安装包内容。

[同步清单](../evidence/mise-feedback-20261222/sync-check.json)。
