# 本地地形与地表建筑

## 在客户端生成

打开桌面客户端的「设置中心 → 地图模型」。在「地表精细模型」下点击「下载并生成」或「一键生成」。可自动查找游戏，也可直接选择自己的游戏安装目录或含 `romfs.bin`、`index.json` 的 `romfs` 目录。无需启动游戏或安装开发工具。请只使用可信的本机游戏数据。

- 首次运行下载并校验约 56 MiB 的生成工具。下载失败时，可另行获取 [hyrule-3d-tools-v1.zip](https://github.com/yoosl/hyrule/releases/download/v1.4.5/hyrule-3d-tools-v1.zip)，在「共用生成工具」下点「离线导入」并选择原 ZIP。
- 请预留 1.2 GiB 可写空间。生成需要几分钟，可以继续浏览地图。全部校验通过后启用新地图，中止或失败会保留旧地图。生成时请勿退出客户端。
- 工具和生成结果保存在 `data/.landscape-local/`，后续可离线打开。旧版手动生成的 `data/.landscape/` 仍可读取。游戏文件和生成数据不会上传。可在「设置中心 → 地图模型」重新生成。
- 范围为地表。地标巡览可直接定位海拉鲁城堡、双子山、卓拉领地等地。地底精细地图由客户端的 `src/underworld.py` 独立生成，复用同一工具包中的 ReadMesh 和本机游戏数据。地底缓存位于 `data/.landscape-local/depths-detail-v1.bin`，请勿打包。

## 开发者说明

本工具为桌面地图生成覆盖地表的建筑与高程分区、深穴轮廓和 17 个局部地形与线条区域。下表列出兼容旧版的三个独立样区。游戏目录只读，程序、存档与线上更新源不参与生成。默认从已有的本地游戏目录中寻找 `romfs.bin` 和 `index.json`。如有多个版本，请明确指定对应文件夹。

| 区域 | 地图中心（东、北） | 边长 | 高度网格 | 主要对象 |
| --- | --- | --- | --- | --- |
| 海拉鲁城堡 | −255，995 | 1040 m | 833 × 833 | 主楼、塔楼、城门、围墙、浮岛与外围崖壁 |
| 哈特诺村 | 3415，−2155 | 960 m | 769 × 769 | 民居、风车、裁缝店、石桥、木桥 |
| 双子山 | 1355，−1755 | 1200 m | 961 × 961 | 峡谷、驿站、鸟望台、神庙入口与桥梁 |

其余 14 个区域的范围由 `src/building_tiles.py` 中的 `DISTRICTS` 定义，包括地表四族聚落、监视堡垒、卡卡利科村、一始村、沃托里村、克洛格森林、时之神殿遗迹、海利亚大桥、卡拉卡拉集市、阿卡莱堡垒遗迹和阿卡莱古代研究所。双子驿站位于双子山区域。

## 源码构建环境

- 在项目根目录使用 Windows x64、Python 3.12、NumPy、SciPy、Pillow、ContourPy、zstandard 和 .NET Framework 4 的 C# 编译器。仓库已有的 `src/map_icons.py` 和 `data/hd/ground-*.zip` 也会用到。
- 仓库内的 `scene_reader.py` 只读取建模需要的场景记录。离线子进程需要 x64 `libzstd.dll`，示例环境使用 Git for Windows 的 `mingw64/bin`。
- 另行准备 [Ozibaldone 的地图工具源码](https://github.com/Ozibaldone/TOTK-Recomp-3D-Live-Map/tree/2499eaf701dbab6101b0bd60d3f88838dc736d76/tools) 中的 `bfres.cs`、`mc_core.cs`、`mc_index.cs`、`mc_attr.cs`、`mc_vertex.cs`，连同原项目的 `LICENSE` 放入 `.build/landscape-study/`。不要把外部源文件或编译结果加入客户端包。仅处理可信的本地游戏数据。

在项目根目录使用 PowerShell 编译一次读取工具。

```powershell
$ErrorActionPreference='Stop'
$compiler=Join-Path $env:WINDIR 'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
$src=@('mc_core.cs','mc_index.cs','mc_attr.cs','mc_vertex.cs','bfres.cs') | ForEach-Object { Join-Path '.build/landscape-study' $_ }
& $compiler /nologo /target:exe /platform:x64 /optimize+ /unsafe /codepage:65001 /out:.build\landscape-study\ReadMesh.exe tools\landscape\ReadMesh.cs $src
if($LASTEXITCODE){throw 'compiler failed'}
```

## 构建可独立运行的工具包

使用单独的 Python 3.12 x64 虚拟环境，安装 `tools/requirements.txt` 和 `numpy==2.5.4 scipy==1.18.1 pillow==13.0.0 contourpy==1.4.0`。运行 `python tools/landscape/pack_worker.py`，得到 `.build/hyrule-3d-tools-v1.zip`。构建器只收集运行环境、独立读取程序及对应源码和许可，不读取游戏目录。重新构建后需改用新的资产名称和 URL，并在 `src/landscape_job.py` 固定实测长度及 SHA-256。已发布客户端依赖原始 ZIP，请勿覆盖。

## 手动生成与验证

```powershell
$env:OPENBLAS_NUM_THREADS='1'
python.exe -I -B -X utf8 tools/landscape/preview.py
python.exe -I -B -X utf8 tools/landscape/mainland.py
python.exe -I -B -X utf8 tools/landscape/districts.py
python.exe -I -B -X utf8 tools/landscape/ground.py
python.exe -I -B -X utf8 tools/landscape/cliffs.py --reuse-survey
python.exe -I -B -X utf8 tools/landscape/shafts.py
python.exe -I -B -X utf8 tests/test_building_tiles.py --local
python.exe -I -B -X utf8 tests/test_ground_tiles.py --local
# 可单独更新区域，并显式指定游戏数据所在目录
python.exe -I -B -X utf8 tools/landscape/preview.py village --romfs 'D:\Games\TOTK\romfs'
# 使用临时桌面配置测试基础安装和已生成的区域
python.exe -B -X utf8 tests/test_relief.py --ui
python.exe -B -X utf8 tests/test_relief.py --ui --game
```

第一次运行 `mainland.py` 会读入 80 个地表分区的静态与动态场景，另读城堡和雷之神殿，并将场景清单保存在 `.build/mainland/survey.json`。仅在数据源、游戏版本与场景读取规则未变时用 `--reuse-survey` 复用清单。更换数据源时，为各脚本传入相同的 `--romfs` 参数并重新按顺序执行。工具以建筑外观为主，排除了大部分室内、动态实体、剧情效果和零散小道具。卡卡利科村的陈设组映射到同原点的房屋外壳。对缺少同名模型的建筑，读取其本地场景包内指向的模型名。先前未收录三殿基座等别名的清单需要完整重建一次。树干保留静态绑定姿态，透明叶片按原有的覆盖范围生成树冠，避免将整张叶片平面绘为实色。这套地表生成流程不包含天空、地底、部分洞内建筑和个人自建房间。

输出位于 `data/.landscape/`，每个区域独立写入临时文件后替换。重启客户端以发现新增区域。损坏的文件可以单独重建。移走全部区域文件后，客户端隐藏地标巡览入口，基础地图和清晰增强仍可用。不要将本机生成的几何数据和开发工具提交、打包或上传。客户端构建只收录标准资源清单。

## 数据与限制

- 地图坐标使用东、北，缓存使用东、南。主地形按 Morton 顺序读取多个层级的高度块，并在 1.25 m 网格上取样。城堡上层使用独立高度带。外圈和水面与原地形衔接，大幅冲突的样本保留原地形。洞穴、遮挡处和浮岛底部只作示意。
- 参考 [TerrainArc 读取实现](https://github.com/Ozibaldone/TOTK-Recomp-3D-Live-Map/blob/2499eaf701dbab6101b0bd60d3f88838dc736d76/tools/export.cs) 的高度差分格式。模型根据场景中的位置、缩放与旋转放置，近景优先选用较高精度的网格并保留法线与顶点明暗，远景优先简化网格。神庙入口用程序生成。配色、地表线条和光照由地图工具绘制，不带原始模型材质或室内布局。
- 路网和水岸取自现有底图，等高线来自采样高程。建筑平面按三角形投影计算墙体、屋顶和桥面，属于制图近似。二维增强无法恢复原图未记录的细节。
- `HYL1` 由 4 字节标识、4 字节小端 JSON 长度、对齐的区域描述、以 1/32 m 为单位的有符号高程、城堡上层、湿地掩码、矢量路径、三角形组成。桌面进程仅向带本机会话的请求提供白名单中的区域文件，单份上限 24 MiB。地图按需加载一个区域，低画质关闭投影。
- `mainland/index.json` 给出每个 400 m 方格的近景和远景包围盒、长度与三角形数，跨界建筑只存一份。每个 `HYC2` 文件由 zlib 压缩，解开后为 16 字节文件头（标识、对齐后的描述长度、顶点数、索引数），随后是分组描述、16 字节定点顶点和 32 位索引。服务仅按清单接受已登记的数字编号和层级，单份上限 48 MiB。客户端按视野、距离和画质动态读取，关闭立体建筑时释放相应显存。
- `ground/index.json` 采用 `HGT1` 清单，列出以 400 米为边长的地表分区。生成时优先取第 8 级可用高度页，再依次查找较低层级。每页有 641 × 641 个小端 16 位样本，按两个方向差分并以 zlib 压缩，边界共用相邻页顶点。最高位为水域标志，其余位记录偏移 128 米的高度，单位为 1/32 米。近景最小采样间距 0.625 米，实际细节受游戏原始高度页限制。每次组合视野周边 3 × 3 页，内存缓存最多保留 16 页。精细地形关闭或缺少数据时仍可使用原有地形。
- `cliffs/index.json` 与对应的 `HCR1` 分区保存本机岩壁，按三角形中心分区。生成器额外遍历 80 个地表分区的洞口组合，按项目名区分同名的 `Group00`。压缩前每份文件含 12 字节头、8 字节定点顶点和 32 位索引。客户端为当前视窗生成选点高度，并直接绘制岩壁的立面与悬挑。缺失或损坏的岩壁分区回退到原有高度网格。精细地形开关同时控制岩壁，生成结果只保存在本地。
- `shafts.json` 从深穴场景中识别洞口，按底图轮廓估算 128 个方向的半径。城堡、火山口和井口单独处理，地面不随地下深度下降。洞壁深度、配色、轮廓过渡属于示意，迷宫活动闸门保留通行状态。七处被地面、树木或水面遮住的入口不在上层开孔。模型与地形不会随剧情和玩家改动而变化。
- 参考工具中采用 MIT 许可的部分见 [许可原文](LICENSE-Ozibaldone.txt)。外部 `mc_*.cs` 文件头注明源自 [dt-12345/MeshCodec](https://github.com/dt-12345/MeshCodec) 且受 GPL-2.0 约束。生成时读取工具作为独立进程运行。工具 ZIP 的 `reader-source/` 收录读取程序对应的源码、构建命令与许可。
