# QuarkOpen 本地规范修正

保留上游 1.4.6 的源码提交、默认配置、界面和业务实现，只做以下调整：

- postinst/postrm 在子 shell 中以 `exit 0` 成功结束，避免 APK 拼接钩子时
  提前退出默认处理；离线根目录下不操作宿主服务和 LuCI 缓存。
- 移除使用 `$1 == upgrade` 判断升级的自定义 prerm，服务启停及升级处理
  使用 OpenWrt 默认钩子；postinst 不再重复启动服务。
- LuCI 显式提供兼容上述调用方式的 postinst，保留原有缓存清理和 rpcd reload。
- 交叉编译传递 SDK 的 CPPFLAGS/LDFLAGS，交由 SDK 在打包阶段 strip。
- 仅卸载来源为 `quark-open`、类型为 `fuse`/`fuse.quarkopen` 的挂载；
  其他磁盘、其他 FUSE 或无法确认归属的挂载点别名均拒绝操作。
- pidfile 兜底清理核对 `/proc/<pid>/exe`，不根据命令行中的关键词杀进程。
- 运行包、LuCI 包及对应元包的 release 均从 1 增至 2。

未改动上游 C 源码、TLS、Token 服务、上传方式、默认开关及页面功能。
因此本次修正不能视为对这些上游业务行为的安全保证。

验证命令（不操作真实挂载、进程或系统服务）：

```sh
python3 -B apps/quarkopen/tests/test_safety.py
```

测试覆盖钩子 sourced/拼接顺序、离线安装、脚本语法、挂载归属和 PID 归属。
IPK/APK 的实际升级能力仍取决于发布 SDK 的默认脚本；源码和桩测试通过
不代表已完成真实 SDK 构建或设备安装验收。
