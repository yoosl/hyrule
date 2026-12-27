# hyrule

项目包含 Windows 客户端源代码、服装数据库、离线图像和构建工具。请从项目根目录的固定入口「hyrule.exe」启动。参见 [使用说明](使用说明.md)、[更新日志](更新日志.md) 和 [版本清单](versions)。

## v1.2 · 海拉鲁百科

左栏「百科」包含武器、怪物、材料、料理模拟、库存推荐和余料建造。界面用法和估算范围见[使用说明](使用说明.md)。数据与图标随版本程序离线携带，沿用原有的 23 份共享资源。

- 先运行项目原有的世界扫描流程。需要重新生成百科数据时，在项目根目录运行 `python.exe -B -X utf8 tools/handbook.py "<游戏目录>"`，读取本机 1.4.3 资源、消息、图鉴、烹饪表、物品属性和地图扫描缓存。脚本需要原扫描环境、NumPy、Pillow 和 texture2ddecoder。仅更改规则时可加 `--skip-icons`。构建客户端无需重新扫描。
- `src/web/handbook.json` 收录 175 个装备及箭矢条目、111 个怪物类条目、251 种材料、27 种左纳乌装置、173 条料理匹配规则和 18,952 条点位关联。一个地点可能对应多个条目。内置 `guide-icons.zip` 按需提供 724 个图标。图像和游戏文本仅用于本机离线工具，公网发布前需单独核对授权。
- `src/saves.py` 解析图鉴枚举、武器损坏计数和四类装备袋。未识别字段保留未知状态。原始存档不提供给网页。怪物、装备位置复用地图图层、开箱标记和导航。
- `src/web/kitchen.js` 按游戏表顺序匹配配方，用不同种食材满足不同槽位。推荐搜索不超过库存的目标食材组合，再尝试常见辅料和药引，按效果强度和所选次序排序。属于有限候选搜索，未穷举所有组合。规则核对参考[料理机制](https://www.scribd.com/document/836734999/Tears-of-the-Kingdom-Cooking-Explanation)、[料理计算器](https://github.com/Echocolat/TOTK-Cooking-Calculator)、[余料攻击力](https://www.zeldadungeon.net/wiki/index.php?mobileaction=toggle_view_desktop&title=Fuse_Attack_Power)和[地底武器类型](https://github.com/zeldamods/radar-totk/blob/main/build.ts)。
- 运行 `node.exe tests/test_handbook.cjs` 检查配方、库存上限、全目标推荐和组合数值。运行 `python.exe -I -B -X utf8 tests/test_language.py --screens` 检查六个页面。按下文设置 PYTHONPATH 后运行 `python.exe -B -X utf8 tests/test_atlas.py --workshop` 验证存档副本和界面联动。

## v1.1.1 · 中英文客户端

打开 `hyrule.exe`，按 Ctrl + 逗号，选择简体中文或 English 即可切换。界面支持在运行中切换和下次启动恢复。已有用户的收藏、设置、存档来源及路线继续使用原来的本地目录。项目根目录已改为 `hyrule`。

- `src/web/i18n.js` 和 `en.json` 维护界面和动态消息的翻译。`history.en.json` 与 `更新日志.md` 一一对应。新增日志使用功能描述，省略内部编号。
- `names.en.json` 来自本地游戏简中和美式英文资源的同名消息及装备数据。使用现有数据即可离线构建。需要重新生成时，从项目根目录在生成 `.build/scene/cn.json` 后运行 `python.exe -I -B -X utf8 tools/english_names.py "游戏根目录"`。只处理地图引用的名称，不改动游戏文件。
- 运行 `python.exe -I -B -X utf8 tests/test_language.py --screens` 验证语言切换与搜索。界面测试使用临时偏好与空存档目录。
- 中文界面标题为「海拉鲁大陆」，英文为「hyrule」。侧栏用的五字标题字体已包含在 `src/web/heading.woff` 中，修改字形时可用已安装 fontTools 的 Python 运行 `tools/title_font.py` 重新生成。常规构建无需 fontTools。题字修订标记为 `v1.1.1-title`。
- 更名前的 Git 标签 `v1.1.1` 保留。更名修订使用 `v1.1.1-hyrule` 标签，客户端版本仍为 v1.1.1。请勿通过公网更新分发同版本的不同构建。

## 在线更新

日常启动请使用 **hyrule.exe**。这是带公钥的固定启动器。它验证同目录的 atlas-release.json，以签名清单选择带版本号的程序。安装方法与更新页面见 [使用说明](使用说明.md)。本项目默认未连接公网服务，更新工具不会上传文件。

### 更新源

- 在工作空间双击「启动本机更新源.cmd」，或运行 `python.exe -I -B -X utf8 tools/update_feed.py` 可临时启动本机测试服务。设置中心选择「关于与更新 → 添加地址」，填写 `http://127.0.0.1:18261`。按 Ctrl+C 停止服务，下拉框选择「本地清单」即可恢复本地模式。相同版本时显示已是最新。可用 `--build` 测试 .build/out 里的未发布构建。服务仅提供签名清单与白名单内的文件，不提供工作空间目录列表。
- 静态站点需要发布 `latest.json` 与 `objects/<SHA-256>`。在本项目中运行 `python.exe -I -B -X utf8 tools/update_feed.py --export .build/site-v1.1.1 --base v1.0` 将内容导出到**新的空路径**。指定基础版本时省略与该版本相同的资源，省略 --base 时包含当前全部资源。以所有目标客户端都已有的共享数据为基线，确保有权分发每个文件。
- 先将 objects 合并到受控的 HTTPS 目录并保留旧对象，再更新 latest.json。应直接提供文件，禁用清单长期缓存。客户端输入该目录的 URL。未配置地址时优先使用客户端旁边的 UpdateFeed/latest.json 与 UpdateFeed/objects，否则仅校验本地 atlas-release.json。没有配置网站或上传时，其他电脑不会自动收到新版本。
- 更新清单为 UTF-8 的 JSON 信封，payload 是签名正文的 Base64，signature 是对应签名。正文含产品、格式、版本、签发和到期时间、更新条目以及主程序与 23 个资源的字节数和 SHA-256。客户端按散列值构造下载地址，不接受清单提供的命令或任意路径。支持 v1.1、v1.1.1 形式的递增版本。在线清单有效期 180 天，过期后需要重新签发。已安装版本仍可离线启动。不要以同版本号在线分发不同程序。

### 断点、修复与离线包

- 发布目录可直接通过「选择目录」导入，也可部署到 HTTPS 站点。普通源需直连。服务器支持 `Range: bytes=N-` 和正确的 206 Content-Range 时可以续传。若服务器仅返回 200，客户端从头处理当前文件。
- GitHub Releases 模式使用 [最新正式版附件](https://docs.github.com/en/repositories/releasing-projects-on-github/linking-to-releases)。用 `python.exe -I -B -X utf8 tools/update_feed.py --export .build/github-v1.1.1 --github --base v1.0` 在本机生成 `latest.json` 和 `<SHA-256>.bin`，作为同一正式版的独立附件。导出命令不联网。客户端输入 `所有者/仓库名`。仅允许 GitHub 和指定附件域名之间的 HTTPS 跳转。已保存的源最多 20 个，手动切换，默认仅使用本地清单。
- **增量源不一定包含修复文件**。需要完整修复能力时，在授权范围内省略 `--base` 导出全量对象。共享目录中保留历史资源。GitHub 最新版只能访问该版本的附件。没有所需文件时，用与安装清单匹配的完整 ZIP 恢复。
- 下载使用 `Update/stage/<清单摘要>/<文件摘要>.part`，完成后校验字节数和 SHA-256。清理仅处理目录摘要与签名清单匹配、且文件名来自清单的缓存。自动清理会保留近期中断的下载，正常启动时回收已安装或闲置超过 7 天的缓存。清理、写入和安装共用安装锁。
- 修复以已安装版本的签名清单为准，只恢复 23 个资源中的异常项。启动修复窗口不依赖地图文件。离线升级验证 ZIP 内的签名清单、版本、有效期和所需对象，与在线升级共用安装器。不会运行 ZIP 内的脚本或替换内置更新助手。

### 签名与启动确认

tools/Sign.cs 通过 Windows 当前用户 DPAPI 保护本机 RSA 私钥，使用 .NET 的 RSA/SHA-256 对清单签名。公钥在 src/release-public.xml，编入启动器、窗口组件与独立更新助手。此签名供地图客户端验签，与 Windows Authenticode 证书无关。私钥在 `.signing/release.dpapi`，不进入 Git、压缩包、更新源或普通缓存。请保留原签名账户和密钥。仅复制加密文件到另一账户无法直接签发版本。tools/release.py --init 只供全新发布身份初始化，已有公钥或密钥时拒绝覆盖。

src/updates.py 在后台检查清单并分块下载文件。签名和散列验证通过、用户确认安装后，主程序释放内置的独立助手到 Update/Updater.exe，然后退出地图。助手再次验证待安装清单和所有文件，将新增资源写到独立的 data/updates 子目录，保留旧版 EXE 并备份选版清单。新版本需完成 WebView、地图与定位界面初始化并回报本轮启动标记。确认后才原子替换清单。失败时旧入口仍可用。正常回退仅覆盖安装与启动检查期间，不监测后续运行中的故障。

### 本机测试

在构建签名版本后，运行 `python.exe -I -B -X utf8 tests/test_updates.py` 进行隔离升级测试。使用 v1.0 K12 归档副本作为基线，编译诊断版助手，测试完整性拒绝、故障回退、保留旧资源和新版启动确认。按下文配置 PYTHONPATH 后再运行 `python.exe -B -X utf8 tests/test_atlas.py --updates` 验证界面。该测试以旧版数据模拟升级提示，旧版原程序本身没有更新页。

另用 `python.exe -I -B -X utf8 tests/test_maintenance.py --recovery` 在临时副本里测试更新源、真实 HTTP 续传和重新下载、清理保护、资源修复、ZIP 导入和启动修复窗口。测试须保留 v1.0 K12 完整包与 v1.1 增量包。

## v1.0 同版本更新 K12 · 共享地图资源

- 本机直接双击根目录的 EXE，保留旁边的 data。Windows 程序内只包含宿主、界面、窗口图标、更新日志及所需数据的 SHA-256 清单。23 份地图资源由 src/atlas_data.py 按固定列表加载，启动时验证内容。数据目录不存放用户设置或存档。
- data/hd 的 15 个图包提供三层高清底图，images.zip 包含远景地图及服装图标，其余 7 份 JSON 包含点位、状态、地名、服装、配方、材料和存档索引。运行时不需要 hd/sources.json 或独立的 compass.ico。
- 使用 `构建.cmd --build-only` 时，.build/out 下的本地测试程序直接借用本仓库的 data。临时构建目录会在构建结束后清理。开发模式可运行 `python.exe -I -B -X utf8 tests/test_shared_data.py` 验证资源解析、完整包、零变化和部分变更的增量包。
- 发行包目录保留各历史版本的 ZIP。清理前已按版本清单比对 ZIP 和包内 EXE 的 SHA-256。需要旧版时将对应 ZIP 解压到独立目录。该次标签为 `v1.0-K12`，原 `v1.0` 的单文件客户端保存在「发行包/v1.0-数据分离前」的 ZIP 中。

### 后续升级

首次使用或独立迁移时选择完整包。发布后续版本时，若目标电脑已有 K12 完整包，可执行 `构建.cmd --update-from v1.0`，或在测试通过后执行 `python.exe -I -B -X utf8 tools/publish.py --update-from v1.0`。该发布方式只生成一个增量 ZIP，不会再打包未变化的底图。直接运行构建脚本或不加参数发布则生成独立完整 ZIP。请为每次在线发布递增 VERSION。

增量包相对指定的完整版本计算所有差异，直接解压到已有 EXE 所在目录。资源按内容校验值放入 data/updates 内，旧文件保留原位。每个客户端只采用与自身清单相符的文件。增量包不能单独使用，也不能与早期内嵌资源的单文件版搭配。每份版本清单标明包类型、基础包信息及资源哈希。重新生成开发目录的源数据后，应在独立目录解压旧版完整包来测试回退。

## v1.0 正式版 · 强化助手

H1–H10 覆盖背包读取、材料缺口、整套目标、合并清单、采集地图、采集路线、卢比、已强化等级、密集区域及目标跟踪。入口和操作见 [使用说明](使用说明.md)。

- src/saves.py 按存档字段类型和键配对材料名称与数量，读取卢比及每件装备的最高强化等级。缺少有效数量表时返回未知，物品只有 ID 时保留 ID。库存变化会触发同步。
- src/service.py 按存档来源和玩家隔离 /workplan，校验装备、版本、星级和数量后原子写入本机。手动清单单独保存。游戏存档保持只读。
- src/web/workshop.js 复用图鉴中的原版、ZGW 强化配方。按装备逐级累加剩余费用和材料，合并额外目标后抵扣背包。点位合并已有世界数据和候选来源，按同层半径 200 米计数。路线依次选择水平距离和高差综合代价较低的点。
- data/workshop.json 包含材料名称、装备星级映射及补充来源。重建时先运行下文的 scan_world.py 和 wardrobe.py，保留 .build/scene 缓存，在上一级目录准备 ZGW-Tears-Recomp.zip。再执行 `python.exe -I -B -X utf8 tools/workshop.py "游戏根目录"`。普通构建直接复用数据。
- 在构建依赖就绪并设置下文的 PYTHONPATH 后，单独运行 `python.exe -B -X utf8 tests/test_atlas.py --workshop`。测试用临时存档副本模拟材料、卢比和强化等级的独立变化，并检查整套计算、不同玩家的清单、地图筛选和连续导航。

## v0.9 寻宝导航

导航使用现有定位、只读存档和已载入的地图数据，不引入新的游戏进程访问。/guidance 独立保存经过校验的距离、类别和提示偏好。按图层和 500 米方格索引可追踪点位。雷达约每秒扫描一次，显示距离最近的 100 处。角色坐标变化时更新导航卡片，当前目标与临时切换队列只在本次会话生效。

独立悬浮条由 WinForms 绘制。主窗口隐藏时，悬浮条计时器向 WebView2 发出刷新消息，保持定位和进度更新。若隔断数秒未收到状态，悬浮条提示等待连接。旧三键配置在载入时追加导航快捷键，已占用的自定义按键优先保留。

## 版本管理

本目录是独立的本地 Git 仓库。起始版本为 v0.1，主分支为 main。程序只从 [VERSION](VERSION) 读取版本号。EXE、压缩包和构建缓存不进入 Git，代码、数据、图标、依赖版本及版本校验清单随源码提交。请保留发行包目录，用于原样回退。

| 位置 | 内容 |
| --- | --- |
| hyrule.exe | 固定入口。保留 atlas-release.json、版本程序和 data |
| 发行包/hyrule-v1.1.1.zip | 含离线数据的完整中英文客户端 |
| 发行包/hyrule-v1.1.1-增量-基于v1.0.zip | 在 v1.0 K12 或 v1.1 共享数据目录内解压，保留原有资源 |
| 发行包/王国之泪实时地图-v1.0.zip | 包含 EXE、完整 data、使用说明、更新日志和第三方许可 |
| 发行包/v0.5-主题更新前 | 配色功能发布前的 v0.5 程序压缩包和校验清单，对应原标签 `v0.5` |
| 发行包/v0.5-设置中心更新前 | 设置中心发布前的 v0.5 程序压缩包和校验清单，对应标签 `v0.5-theme` |
| src/web/settings.js、settings.css | 设置中心、分类导航及面板快捷入口，同版本更新对应 `v0.5-settings` |
| src/web/themes.js、themes.css | 主题选择、快捷键与配色变量，同版本更新对应 `v0.5-theme` |
| src/navigation.py | 图钉、路线和视野的字段校验与本地存储 |
| src/web/guidance.js、guidance.css | 目标导航、距离与方位、附近目标索引、分段导航、雷达和独立悬浮条的数据同步 |
| src/web/navigation.js、navigation.css | 图钉、测距、多目标路线、传送点、悬停卡片和导航面板 |
| src/web/camera.js | 滚轮与拖动缓动、浏览历史、小地图和视野恢复 |
| src/AtlasWindow.cs、tools/compile_window.py | Windows 窗口、显示器、快捷键、托盘与构建脚本 |
| src/web/desktop.js、desktop.css | 迷你模式、悬浮窗操作和桌面偏好 |
| versions/v1.0.json | EXE、压缩包、更新日志、服装配方、强化材料、世界点位及离线图像包的 SHA-256 |
| src/web/wardrobe.js、wardrobe.css | 图鉴视图、套装缺件、强化明细、模组分类和入口对照 |
| tools/wardrobe.py、data/wardrobe.json | 原版与 ZGW 两套属性、强化材料和地理入口数据 |
| src/web/world.js、world.css | 分类、全局搜索、分组浏览、附近地标和视口内标记聚合 |
| src/client.py | Windows 窗口、文件选择和自检 |
| src/saves.py | 只读选档、游戏内时间、坐标、预览图层、装备和开箱记录 |
| src/realtime.py | 核验运行版本、存档归属和主场景，只读获取玩家变换 |
| src/trails.py、src/web/trails.js | 只读解码足迹、按玩家保存实时采样、绘制和回放路线 |
| src/web/movement.js | 连续定位、插值、跟随暂停与存档回退 |
| src/service.py | 本机界面资源、存档同步、收集动态和手动进度持久化 |
| src/web | 地图界面、样式和交互逻辑 |
| data | 服装、地名、装备映射、图像包和应用图标 |
| tools | 构建、校验和打包 |
| tests | 存档联动和窗口回归测试 |

## 桌面客户端

v0.8 在 WebView2 窗口显示前加载 AtlasWindow.dll，沿用主窗口的 WinForms 消息循环。MapWindow 通过 RegisterHotKey 注册五组组合键。只有系统确认穿透恢复键已经注册时才可启用鼠标穿透。切换显示、迷你模式或穿透时不会向游戏发送输入。托盘与全局热键共用窗口控制逻辑，退出时注销快捷键并释放托盘图标。

桌面设置经本机会话验证的 /desktop 读写。窗口操作在 WinForms 线程上运行，变更通过 WebView2 消息通知地图。使用桌面窗口.json 保存普通和迷你布局、置顶、不透明度、托盘选项、快捷键及动画偏好。普通窗口和迷你模式分别按显示器设备名记录工作区内的矩形。屏幕变动后约束到可用工作区。应用不会在启动时恢复隐藏状态、鼠标穿透或迷你模式。

运行源码和构建时，tools/compile_window.py 会按需调用 Windows 自带 .NET Framework 4 的 64 位 C# 编译器，将组件生成在 .build 目录。tools/build.py 会将它打包到单文件程序中。最终用户无需另行编译。

在构建依赖就绪后，在本仓库运行下列脚本可单独回归 E1–E8。完整 --ui 也包含此测试。

~~~powershell
$env:PYTHONPATH = (Resolve-Path -LiteralPath '.build\deps').Path
python.exe -B -X utf8 tests/test_atlas.py --desktop
python.exe -B -X utf8 tests/test_atlas.py --guide
~~~

测试会使用临时用户目录和隐藏的应用窗口，检测 Win32 窗口样式、快捷键占用、托盘关闭行为、屏幕切换、重建窗口后的位置、设置入口与紧凑布局。在单屏机器上只执行单显示器检查。测试会向测试组件发送快捷键通知，不向其他窗口发送按键。

## 地图导航

v0.7 的导航叠加层复用地图坐标和三层底图。测距与收集路线均使用水平距离。路线以玩家定位或地图中心为起点，优先处理同层目标。每一步比较同层直达和从已解锁传送点出发的距离。排序时给同层传送增加相当于 180 米的固定成本，减少短距离传送。此成本不计入显示的里程。跨层时从新层已解锁的最近传送点起算，无可用点位时首段单列。结果为建议顺序，不保证最短或可步行。

神庙的 DungeonState 为 Open、Enter 或 Clear 时可用于推荐，完成统计只看 Clear。破魔之根和鸟望台分别沿用 Open 与 IsOpenCannon。只传递已确认解锁的规则编号，不向界面提供原始字段。神庙 152 座，破魔之根 120 个，鸟望台 15 座。

本地 /navigation 与 /view 接口沿用会话验证和原子写入。图钉支持 8 个图标、6 种颜色和备注。路线保存图鉴 ID 与选定位置序号，启动时重新匹配当前定位和传送点。视野保留地图中心、缩放、图层、面板、搜索与筛选。浏览历史在内存保留最多 70 个后退位置，测距点仅在当前会话有效。

在构建依赖已就绪的环境下，用下列命令单独检查导航。完整 --ui 测试也会覆盖此部分。检查使用临时用户目录和游戏存档副本。

~~~powershell
$env:PYTHONPATH = (Resolve-Path -LiteralPath '.build\deps').Path
python.exe -B -X utf8 tests/test_atlas.py --nav
~~~

## 套装与强化数据

v0.6 的图鉴沿用 data/items.json 中的物品 ID。按版本和套装分组，同一组至少覆盖两个部位才算套装。ZGW 配置下共有 103 套，其中 4 套两件、94 套三件、5 套含同部位替换件，另有 2 件独立装备。原版配置下共有 35 套和 30 件独立装备。ZGW 额外扩展的 6 件服装不参与收集统计。

data/wardrobe.json 保存 312 件 ZGW 配置和其中 135 件的原版配置。脚本从两个版本的 PouchActorInfo 提取染色类型、基础防御和 ArmorNextRankActor，按当前阶段的物品 ID 查询 EnhancementMaterialInfo，再读取下一阶段的防御。材料名称来自简中 ActorMsg 和物品别名。ZGW 配置中 310 件可以强化、297 件可以染色，原版中分别为 103 件和 75 件。

入口数据来自 MainField 场景的洞窟、水井和深穴记录。36 件按所属洞窟或水井匹配。61 件地底装备按独立区域或平面距离选取候选深穴，另有 5 件标注附近参考入口。后两类保留 reference 标记，客户端明确提示通路未经核实。入口坐标与宝箱坐标分开保存。

普通构建使用已生成的数据。重新导入时先按下节运行 scan_world.py，保留 .build/scene 中的场景和名称缓存。工作区上一级应有 ZGW-Tears-Recomp.zip 和所需的读取工具。随后在仓库根目录执行以下命令。

~~~
python.exe -I -B -X utf8 tools/wardrobe.py "游戏根目录"
python.exe -I -B -X utf8 tests/test_wardrobe.py
~~~

离线测试可单独执行，检查版本覆盖、套装分组、材料、防御和入口记录。窗口测试 tests/test_atlas.py --ui 额外检查图鉴视图、材料搜索、分类切换、开箱详情、井口、多入口洞窟和地底投影。

## 地图分类与世界点位

自 v0.5 起，客户端直接读取 data/world.json 和 data/world_state.json。前者由 strings 字典和按类别分组的点位行组成，每行依次为图层、东坐标、北坐标、高度、名称索引、详情索引、状态序号。后者按序号从 1 起列出存档字段类型、键、完成值。序号 0 表示仅提供位置。所有存档字段在本机解析，页面只接收完成和无法识别的序号。

地图数据来自本机 1.4.3 游戏的 LocationArea、HiddenKorok、RecycleBox、GameDataList、场景放置表和简中名称表。神庙使用 DungeonState 的 Clear 枚举，树根使用 Open 状态，鸟望台使用 IsOpenCannon。探索洞窟和井使用 IsVisitLocation，魔犹伊使用 IsGetCaveMasterMedal。克洛格护送字段的命名参考 [存档格式讨论](https://github.com/marcrobledo/savegame-editors/issues/395)，回忆顺序与解锁条件对照 [Thonky 回忆列表](https://www.thonky.com/zelda-tears-of-the-kingdom/list-of-memories)。

更新数据时，在仓库根目录运行以下命令。第一步需要含 index.json 和 romfs.bin 的本机游戏根目录、Python 的 zstandard 包，以及工作区相邻的 Master Cycle Zero/tools 中的 BYML、MSBT、Murmur3 读取工具。缓存位于 .build/scene，只在构建机上使用。普通打包和运行无需重新扫描。

~~~
python.exe -I -B -X utf8 tools/scan_world.py "游戏根目录"
python.exe -I -B -X utf8 tools/world.py
python.exe -I -B -X utf8 tests/test_world.py
~~~

大地图宝箱使用 MainField 和 MinusField 中带物品的实际放置记录。排除已打开的布景、不可开宝箱和 LargeDungeon 的重复局部场景。SmallDungeon 的室内坐标不能直接投影到大地图，按对应神庙入口索引，保留各自的开箱字段。使用 ZGW 服装记录附加 159 个特制宝箱。数据不包含个人收集进度或玩家轨迹。

## 高清底图

data/hd 保存三层地图在 36,000 × 30,000 原始分辨率下的切片。每层有 60 × 50 张 600 × 600 像素的 WebP，每张覆盖游戏内 200 × 200 米，左上角为西 6,000 米、北 5,000 米。离线客户端按视野读取，本机服务只接受预先索引的切片地址。缩小时或图像加载期间，继续显示原有远景底图。图像的固有分辨率为每米 3 像素，超出该密度的放大会插值显示。

正常构建直接使用仓库中的图像包。仅在需要从本机游戏重新导入时，运行 `python.exe -I -B -X utf8 tools/import_hd.py "游戏的romfs目录"`。需要包含 index.json 和 romfs.bin 的本地目录，以及 numpy、Pillow、zstandard 和 texture2ddecoder。导入脚本将替换工作区内的高清图包，以原底图选取同一区域的场景变体，在 sources.json 中记录来源文件名和与远景参考图的平均像素差。导入依赖不随客户端发布。

## 存档联动

按字段类型与编号读取 progress.sav 中的 PlayerStatus.SavePos 和场景，结合位置一致的 caption.sav 解析日期与预览图层。神庙使用同编号预览中的入口。大地图坐标按世界 X、负 Z、高度减 106 换算。缺少可用图层时，世界高度低于 −100 米按地底估算，达到 950 米按天空估算，其他按地表估算。非大地图场景不投射室内坐标。

按玩家和槽位合并 save、save-tx/work 和 save-tx/ready-*，内容相同的副本优先取正式档。读前读后核对文件状态，不扫描 save-backup。若同一玩家有多个账号且暂存目录未说明账号，暂存档会单列。联动设置和历史只保存在本机用户目录中，不包含原始游戏文件，不写入旧版手动进度。

## 实时定位

客户端仅为 totk.exe 请求查询与读取权限。根据游戏日志中的挂载目录核对玩家和账号，校验 0.5.4、游戏 1.4.3 与已知布局。使用场景标识过滤独立场景，读取 Player 坐标和旋转。布局和版本检查参考工作空间中基于 Purah Pad 的适配代码，许可见 [MIT 声明](src/LICENSE_PURAH_PAD.txt)。

地图可见时通过本机带会话校验的 /player 接口获取当前姿态，客户端不能指定进程或地址。位置样本和存档收集互相独立。选定文件或固定槽位时保留存档定位。

## 探索轨迹

v0.4 中的 A7 支持两种来源。存档足迹只读取当前已验证的 progress.sav 同目录的 footprint.sav。字段和坐标编码参考 [TotK 足迹格式分析](https://www.taricorp.net/2023/totk-footprints/)，结合本机样本验证索引、南北方向、图层和传送标记。桌面端按顺序回放去重后的点。原生足迹不含精确时间。

实时轨迹由本机服务从有效定位中抽样，默认开启，暂停记录后偏好随存档联动设置一起保存。浏览器暂停轮询时由服务补采样。使用 Windows 本地应用数据目录的 探索轨迹.sqlite3，按存档来源和玩家分开保存时间、坐标、图层和分段标志。每位玩家保留约十万个点。/trail 仅返回当前玩家的记录，/clear-trail 需要会话验证、同源请求和当前玩家范围标识。数据库不放入发行包或 Git。

运行 `python.exe -I -B -X utf8 tests/test_trails.py` 可用合成数据验证解码、换层、断线、重启、玩家隔离和清除。原 v0.4 保留在 Git 标签 v0.4，同版本足迹更新标记为 v0.4-A7。旧版发行文件保存在 发行包/v0.4-足迹更新前 目录。

tests/test_atlas.py --ui 使用临时副本与模拟位置测试重连及关闭开关。如需实测，在已进入游戏大地图且安装构建依赖的环境下运行 `python.exe -B -X utf8 tests/test_tracking_live.py`。该脚本使用隐藏的地图窗口和临时设置，不控制游戏。

## 发布下一个版本

例如从 v1.0 升级到 v1.1 时，先将 VERSION 改为 v1.1，在更新日志顶部添加同名二级标题、一行简介及以「- 」开头的改动条目。客户端从这份日志直接生成历史列表。完成代码改动与测试后运行构建脚本，保留旧版发行包与校验清单。修订版也可使用 v1.0.1 这样的格式。

在 Windows 64 位环境中使用 Python 3.12、WebView2 和 Git。构建脚本首次需要下载锁定的构建依赖到 .build/deps，当前工作区已准备好该目录。使用者运行 EXE 无需安装构建依赖。

~~~powershell
.\构建.cmd --build-only
$env:PYTHONPATH = (Resolve-Path -LiteralPath '.build\deps').Path
python.exe -B -X utf8 tests/test_atlas.py --ui
python.exe -B -X utf8 tests/test_atlas.py --guide
python.exe -B -X utf8 tests/test_atlas.py --workshop
python.exe -I -B -X utf8 tests/test_shared_data.py
python.exe -B -X utf8 tests/test_atlas.py --updates
python.exe -I -B -X utf8 tests/test_updates.py
python.exe -I -B -X utf8 tests/test_maintenance.py --recovery
python.exe -I -B -X utf8 tools/publish.py --update-from v1.0
~~~

也可直接双击「构建.cmd」执行构建、自检和发布。只想在原版本上重新构建时用 --build-only，结果在 .build/out。发布脚本不覆盖已发布的同名版本。内置自检可在没有游戏存档时检查地图和交互入口。完整联动测试需要至少两份可读的本地存档，测试通过临时副本模拟保存，不写入实际存档。

发布完成后在本目录检查变更，再提交版本并打标签。以下示例使用 v1.1。

~~~powershell
git status --short
git add -- VERSION README.md 使用说明.md 更新日志.md 构建.cmd src data tools tests versions
git diff --cached --stat
git commit -m "发布 hyrule v1.1"
git tag -a v1.1 -m "hyrule v1.1"
git log --oneline --decorate
~~~

使用旧版可以单独解压对应发行包，无需切换 Git 分支。需要并排检查旧版代码时，可在本目录使用 git worktree add --detach ../地图源码-v0.1 v0.1。Git 会在旁边创建独立的旧版源码目录。

## 数据与隐私

data/images.zip 包含本地旧地图的原始二进制图标和地图切片。data/items.json、data/land.json、data/lookup.json 可以独立比较和维护。tools/import_assets.py 仅用于从原 HTML 向空目录导入数据，日常构建无需旧网页和原工作区。地图数据按本地游戏与模组版本整理，素材归原作者所有。仓库未设置远程地址。不要把个人存档、进度备份和测试输出加入提交。
