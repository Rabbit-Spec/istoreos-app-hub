# LinkEaseFull 开机业务初始化失败诊断（2026-12-16）

## 结论与边界

已确认兼容启动脚本存在开机顺序错误，并在独立网络命名空间复现同样的业务降级：磁盘正常、回环网络未启动时，本机 HTTP 自检失败，StorageState 为 `recovery_required`；只启用回环接口后，相同程序和配置返回 `ready`。

原始开机时的底层错误未被程序记录，旧系统日志已滚动覆盖。因此这是有现场启动项和差分实验支持的故障机制，不能替代已丢失的原始错误日志。设备尚未做整机冷启动验收。

## 现场证据

设备为 iStoreOS 25.12.6，原安装 `linkeasefull 3.0.32~8664-r1`、`linkease-app-entry 3.0.23-r1`；嵌入 apptunnel 为 `170dea7ec43e`。

- 存储接口：`storagePath=/mnt/sata3-4`、`pathHealth=ready`、`health=recovery_required`，消息为“本机业务服务初始化失败，请检查并恢复原业务状态；基础文件浏览仍可使用。”
- 业务数据库正常打开，约一秒后关闭；没有数据库损坏/重建证据。
- 实际启动项包括 `S100linkeasefull` 和 `S99linkease-app-entry`。
- OpenWrt procd 用 glob 排序后逐一执行启动项，见 [rcS.c](https://raw.githubusercontent.com/openwrt/procd/master/rcS.c)。设备实际顺序为 `S09kmods` → `S100linkeasefull` → `S10boot` → `S11fstab` → `S20network` → `S99linkease-app-entry`。
- 兼容脚本默认 boot 调用 start，start 无条件设置 enabled=1 并 restart 入口服务。
- 设备的 `/etc/rc.common` disable 只删除 `S??name`/`K??name`，所以已有的 `S100linkeasefull` 不会被包中的 disable 清理。

入口服务启动 linkease-full 后，SharedHost 启动本地 Runtime，并通过 127.0.0.1 请求 `/api/version` 做自检。回环网络尚未就绪时，自检失败。SharedHost 回退到基础文件浏览并保存 startupError；后续即使磁盘健康，仍报告 recovery_required。入口的 `/healthz` 检测不代表业务存储已成功初始化，因而不会纠正这个已降级状态。

主目录配置实际上保留了；界面的失败来自业务 Runtime 初始化状态，并非数据位置未保存。

## 隔离差分实验

实验未操作用户设备的网络或磁盘。测试在开发机独立网络命名空间中运行，只使用 fixture 临时存储。生产 `170dea7ec43e` 与本地当前源码的 desktop_local、generation_assembly、runtimegeneration 自检实现没有变化。

将文末诊断用例临时放入 apptunnel/sharedhost，使用 SSD 缓存编译测试二进制，完成实验后移除临时文件。TASK_OUT 指向任务专属 SSD 目录：

```sh
rtk proxy /var/cache/build-cache/run.sh -- go test -c -o "$TASK_OUT/boot-loopback.test" ./sharedhost
sudo unshare -n "$TASK_OUT/boot-loopback.test" -test.run '^TestBootLoopbackDiagnosis$' -test.v
sudo unshare -n sh -c 'ip link set lo up; exec "$1" -test.run "^TestBootLoopbackDiagnosis$" -test.v' sh "$TASK_OUT/boot-loopback.test"
```

回环接口关闭：

```text
health=recovery_required pathHealth=ready
startupError=runtimegeneration: selfcheck version failed: Get "http://127.0.0.1:<port>/api/version": dial tcp 127.0.0.1:<port>: connect: network is unreachable
--- FAIL: TestBootLoopbackDiagnosis (0.39s)
```

只启用回环接口，不配置外网：

```text
sharedhost waiting for outbound network: ... network is unreachable
health=ready pathHealth=ready startupError=<nil>
--- PASS: TestBootLoopbackDiagnosis (0.28s)
```

## 修复与验证

- 兼容脚本优先级改为两位 99，并显式将 boot/shutdown 设为空操作。开机关机由 linkease-app-entry 管理；手动 start/stop/restart/reload 保留原行为。
- 安装迁移精确清理指向 `../init.d/linkeasefull` 的旧 `S100linkeasefull`，不删除自定义服务链接。
- 补查首次开机路径发现，两个包的 uci-defaults 也会在 S10boot 中提前 restart 入口。两处 restart 均移到各自 postinst 的在线安装分支；镜像构建阶段不启动，首次开机只迁移配置并 enable，实际启动交给 S99linkease-app-entry。在线首次安装和升级仍会立即 restart。
- 包 release：linkeasefull 3.0.33-r2；linkease-app-entry 3.0.25-r2；app-meta-linkeasefull 3.0.33-r10。未构建或发布包。
- 初轮回归测试在修复前有 6 个子场景失败；首次开机补查新增测试在修复前有 4 个子场景失败，修复后均通过。`python3 -m unittest discover -s apps/linkeasefull/tests -p 'test_linkease*.py' -q`：33 项通过；Shell 语法、git diff --check 通过。
- 扩大到目录全部测试时，另有未改动的 managed-apps 用例在 kaiplus/agentflow 的 restart 错误码上失败；本次未修改这两项应用。
- 用户设备仅更新兼容 init 并清理其 rc.d 启动项，未替换运行时二进制。备份在 `/root/linkease-startup-backup-20261216T0251`，含原 init、配置、链接清单及此前业务状态小备份。
- 设备执行修复后的 boot/shutdown 后，业务进程 PID、since、两份 UCI 配置均逐字保持；S99linkease-app-entry 仍存在，旧 S100 已消失。没有整机重启。
- 修复后远程复查 system/data-root、system/capabilities、mounts、search/indexes、timemachine/protected-locations 均返回 code=200，存储 health=ready，业务进程仍为原 PID 15471。

## 独立存储问题

内核还报告 `/dev/sda4` ext4 块位图校验错误，`/sys/fs/ext4/sda4/errors_count=417`。当前仍可读写；没有证据证明它触发了本次业务错误。此项需另行安排数据备份和卸载后的离线文件系统检查，未在已挂载磁盘上执行 e2fsck 或修复。

## 临时诊断用例

此用例仅用于隔离实验，不加入普通测试运行；关闭回环接口的实验预期会失败。

```go
//go:build !linkease_lite

package sharedhost

import (
    "context"
    "testing"
    "time"
)

func TestBootLoopbackDiagnosis(t *testing.T) {
    opts, _, _ := desktopStorageFixture(t, t.TempDir())
    opts.Endpoints.SDKAddr = "0.0.0.0:0"
    opts.Runtime = RuntimeOptions{EnableSelfTest: true, ReadyTimeout: time.Second}
    h, err := Start(context.Background(), opts)
    if err != nil { t.Fatal(err) }
    defer h.Close(context.Background())
    s, err := h.desktopStorage.StorageState(context.Background())
    if err != nil { t.Fatal(err) }
    t.Logf("health=%s pathHealth=%s message=%s startupError=%v", s.Health, s.PathHealth, s.Message, h.desktopStorage.startupError)
    if s.Health != "ready" {
        t.Fatalf("business startup failed while original storage is available: %v", h.desktopStorage.startupError)
    }
}
```
