# hyrule 本地打包与 GitHub 发布指南

项目对应 [yoosl/hyrule](https://github.com/yoosl/hyrule)。本地准备工具只构建、签名和校验文件。运行时不会提交代码、推送 Git、创建标签或上传 Release。

## 准备附件

在开发机的项目根目录运行以下命令。

```powershell
python.exe -I -B -X utf8 tools/github_release.py --build-if-new
```

工具读取 `VERSION`，输出到 `发行包/GitHub/<版本>/`。已经有版本记录时只校验原有文件或重新导出缺失的整套发布目录。已有目录被修改时会停止，保留原文件。

| 文件或目录 | 用途 |
| --- | --- |
| `Release.md` | 该版本的说明、下载链接和两个 ZIP 的校验值。下载链接在发布后可用 |
| `assets/hyrule-v1.2.2.zip` | 首次安装和保留旧版本时使用的完整包 |
| `assets/hyrule-v1.2.2-update.zip` | 支持共享资源的旧安装可使用的离线增量包 |
| `assets/latest.json` | 客户端使用的已签名清单，不能手动修改 |
| `assets/<SHA-256>.bin` | 程序和地图资源。每个文件按内容命名，客户端下载前先检查本机已有文件 |

当前版有 27 个附件，包括两个 ZIP、一份清单和 24 个数据文件。每次正式版都提供完整的在线更新文件集，客户端按需下载。这样较早版本可跨版升级，也可修复缺少的资源。已经整理的 v1.1.1 和 v1.2 历史版各有两个 ZIP，仅供手动选择，不能设为 Latest。

## 下一次本地构建

1. 开发机保持原有 Python 3.12、`.build/deps`、签名公钥和受本机 Windows 账户保护的签名材料。不要重新初始化签名密钥。
2. 将 [VERSION](../VERSION) 改为更高版本，更新[中文日志](client/更新日志.md)顶部的版本和条目、英日文日志、[使用说明](client/使用说明.md)及 README。已发布版本保留不变。
3. 在原开发目录运行上方的打包命令。新版本首次运行会编译、签名、自检，生成以 v1.0 共享数据为基础的增量包和单独的完整包，并更新本地启动入口。保留 `versions` 下的各版记录和 `发行包` 下的原始 ZIP。
4. 在项目根目录按需运行以下本地检查。最后一项在临时目录使用回环 HTTP 服务，检查 GitHub 下载路径、旧版升级、新版启动和检查结果。

```powershell
python.exe -I -B -X utf8 tests/test_shared_data.py
python.exe -I -B -X utf8 tests/test_maintenance.py --recovery
python.exe -I -B -X utf8 tests/test_updates.py
python.exe -I -B -X utf8 tests/test_github_release.py
```

如只需校验、导出已有版本，可运行 `python.exe -I -B -X utf8 tools/github_release.py --version v1.2`。

## 确定要公开后

- 首次发布前核对游戏、模组、地图和第三方素材的分发范围。现有本地 Git 历史包含资源，建议单独整理可公开的文件再建立首个公开提交。请勿把整个开发目录、签名材料、个人设置、存档、构建缓存或备份上传。
- 先让远端主分支有可用提交。为每个版本单独[创建 Release 草稿](https://docs.github.com/en/repositories/releasing-projects-on-github/managing-releases-in-a-repository)，标签与版本号完全一致。将对应 `Release.md` 作为正文，只把同级 `assets` 里面的文件作为附件，保持原名和扁平结构。
- 首次上线先发布附件完整的当前正式版，将它设为 Latest。随后补登历史版时取消 Set as latest release，确认[最新清单](https://github.com/yoosl/hyrule/releases/latest/download/latest.json)仍指向当前正式版。以后每次发布新版本保留以前的标签及附件。可在[所有版本](https://github.com/yoosl/hyrule/releases)下载旧包。
- 用独立的旧版副本，在「设置 → 关于与更新」添加 GitHub 源 `yoosl/hyrule`，检查、下载并安装，再确认旧版备份和新版启动结果。发布前本地测试无法验证 GitHub 的实际网络访问和附件重定向。
- 更新清单有效期 180 天。打包工具显示 UTC 到期时间，剩余不到 30 天会提示。请在到期前安排后续版本。过期时已安装客户端仍可运行，新的在线升级和签名 ZIP 导入将被拒绝。
- 已使用早期同版本 v1.2.2 的用户，需要将新版完整包解压到新目录一次。新安装默认检查 GitHub，保留已有用户的更新源和自动检查偏好。自动检查仅提示，下载与安装由用户决定。
