# D435 现场接入与训练素材采集

my_vision_pkg v0.4.0 · 实验版 · ROS 2 Humble

这次把**门型**与**门状态**分开。采集时记录普通房间门、玻璃门、卷帘门，运行时门节点仍回答关闭、半开、全开或未见门。原有门权重与五类消防 YOLO 未改动，尚未拿新采集的现场数据微调。新增 6 类图标识别，和旧模型并行运行。

## 1. 在 Ubuntu 22.04 上升级

已运行 v0.3 的电脑先停止节点，另开终端。先看 git status，保留自己的配置变更。以下操作使用默认的 colcon 分包安装方式。先备份本包旧安装目录，避免新增的入口被老版本遮住。

```bash
source /opt/ros/humble/setup.bash
cd ~/ros2_ws/src/my_vision_pkg
git status --short --branch
git switch main
git pull --ff-only
(cd models && sha256sum -c SHA256SUMS)
python3 -m pip install --user -r requirements.txt
sudo apt update
sudo apt install -y ros-humble-realsense2-camera
cd ~/ros2_ws
backup=$(mktemp -d "$HOME/vision-v3-XXXXXX") && (
  set -e
  for part in build install; do
    if [ -d "$part/my_vision_pkg" ]; then
      mv "$part/my_vision_pkg" "$backup/$part"
    fi
  done
  echo "$backup"
)
colcon build --packages-select my_vision_pkg
source install/setup.bash
ros2 pkg executables my_vision_pkg
colcon test --packages-select my_vision_pkg
colcon test-result --verbose
```

只做回放可跳过 realsense2-camera 的安装。若用厂商自带驱动也不必再装第二份。编译后应有 6 个可执行入口，包括 icon_node 和 vision_reader。每个新终端都先执行以下两行。

```bash
source /opt/ros/humble/setup.bash
source ~/ros2_ws/install/setup.bash
```

## 2. D435 相机的两种启动方式

**本工程负责打开 D435**。建议用可靠的 USB 3 数据线，固定相机和线缆，先让平台保持静止。确认系统能枚举设备，关闭其他相机软件。终端 A 运行以下命令。

```bash
lsusb
ros2 launch my_vision_pkg d435.launch.py
```

这条命令会包含官方 realsense2_camera 的 rs_launch.py，选择 D435 彩色流，默认 640×480、30 帧/秒，关闭深度。推理只用 RGB，不测距，不控制机器狗。相机命名空间与节点名都设为 camera，默认图像话题为 /camera/camera/color/image_raw。可以用 `color_profile:=640x480x30` 指定驱动支持的格式。请对照[官方驱动用法](https://github.com/realsenseai/realsense-ros#usage)和本机 `ros2 launch realsense2_camera rs_launch.py --show-args`，用 `ros2 topic list -t` 核实实际话题，不同驱动版本可能有差异。

**机器狗已有相机驱动**。不要再开一次设备。在列表中找到 sensor_msgs/msg/Image 的彩色原图，替换下面的话题。不要选深度、红外、压缩图或点云。

```bash
ros2 topic list -t
ros2 launch my_vision_pkg d435.launch.py start_driver:=false image_topic:=/camera/color/image_raw
```

终端 B 检查输入和结果。以下例子使用默认话题。只要相机发送的数据格式为 rgb8、bgr8 或 mono8 就可以接入，颜色图标必须用彩色。驱动端出现 profile 错误时确认设备与支持的配置，遇到 USB 占用先退出其他采集软件。

```bash
ros2 topic info /camera/camera/color/image_raw -v
ros2 topic echo /camera/camera/color/image_raw --once --field encoding --qos-reliability best_effort
ros2 run my_vision_pkg vision_reader
```

默认实机模式加载三个 ONNX，禁用模拟降级。预期一个相机发布者和三个推理订阅者。观察节点日志，确认三份权重都已加载，随后查看结果。若 CPU 资源紧张，可先在启动命令末尾加 `use_icons:=false` 关闭新增节点，或降低 config/trained.yaml 中 icon_node 的 max_hz 和 max_regions。更改配置后重新构建。未实际测量目标机器狗的帧率和温度。

## 3. 不接相机也能验证新版

开三个已经加载环境的终端。先停掉其他模拟相机和真实驱动，防止多个来源发到同一话题。回放工具只用于本机验证。

终端 A 只开三个推理节点。

```bash
ros2 launch my_vision_pkg d435.launch.py start_driver:=false
```

终端 B 将保存的图标按 RGB 原图格式循环发布。

```bash
python3 ~/ros2_ws/src/my_vision_pkg/examples/replay_icons.py
```

终端 C 读取新结果。

```bash
ros2 topic echo /fire_icons --once
ros2 run my_vision_pkg vision_reader
```

每隔约 2 秒切换图标组合。可看到 alarm 和 evacuation 两组及细类。输入画面属于参考图标，门模型和原五类模型的预测不用于评价。停止回放后，已接收过消息的读取器约 2 秒后应提示过期。旧的 `ros2 launch my_vision_pkg vision.launch.py` 仍保留三节点模拟演示。要让旧版模拟相机同时运行三个真实模型，可用 `use_mock_camera:=true use_icons:=true config_file:="$HOME/ros2_ws/src/my_vision_pkg/config/trained.yaml"`。

## 4. 笔记本电脑采集程序

Windows x64 便携版解压整个目录，保留旁边的 _internal，双击 DoorCapture.exe。无需 ROS、PyTorch 或登录。源码运行可选 Windows Python 3.11 x64，使用下面的 PowerShell 命令，在仓库根目录执行。

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r tools/requirements-capture.txt
.\.venv\Scripts\python.exe tools/collect_doors.py
```

如果笔记本电脑是带桌面的 Ubuntu x86-64，在仓库根目录执行下面命令。RealSense SDK 及 USB 设备访问权限需在该机可用。

```bash
sudo apt install -y python3-tk python3-venv
python3 -m venv .venv
.venv/bin/python -m pip install -r tools/requirements-capture.txt
.venv/bin/python tools/collect_doors.py
```

程序通过 pyrealsense2 请求 640×480 BGR 30 Hz，要求只连接一台 D435。也可手动选择普通 USB 相机。USB 0 可能是笔记本内置摄像头，采 D435 时优先选 D435。未选择设备前不会打开相机，断流暂停并提示，排障后重新打开。

### DoorCapture 0.5 · 快速采集

本次更新只涉及采集工具和数据划分。ROS 推理仍为 v0.4.0，无需替换权重或重新编译即可在笔记本上采集。原版 photos 下已有的 JPG 和同名 JSON 可以一起参与筛选。

**第一次使用**

1. Windows 解压整个目录，保留 _internal，双击 DoorCapture.exe。默认保存到用户主目录下的 Pictures/DoorCapture。若要用其他目录，先点“目录”再开始拍。也可以选择上次使用的根目录继续补拍。
2. 选“演示”可先试用，图片进入 demo，不进入训练集。实拍时用 USB 3 数据线连接 D435，退出其他相机软件，选 D435 后点“打开相机”。等待预览稳定。USB 0 可能对应电脑内置摄像头。
3. 程序预填下一个未使用编号。首次拍摄可直接用 D001，再次拍同一扇门要手动填回上次的编号并按 Enter。不要把一扇门的三个状态分成三个编号。状态与门型由现场人员选择。
4. Q 普通房间门、W 玻璃门、E 卷帘门。假设是一扇关闭的玻璃门，按 W 再按 F1，保持门关闭，缓慢移动摄像头改变视角。倒计时结束后查看保留数量。等门稳定在半开或全开后分别按 F2、F3。不要在开门过程中继续拍上一批。
5. 换到下一扇实体门才按 N。F4 拍无门背景，自动换用独立的 BG 编号。另一个背景地点要按 N。同一扇门附近裁出的背景可能泄露场景信息，建议背景另选地点。
6. 点击“结束并划分数据集”，或在有新现场照片时正常关闭窗口。等待报告出现。长时间采集可分阶段导出，每次都会扫描该目录内全部 photos。程序只在本地处理文件。

| 操作 | 快捷键 |
| --- | --- |
| 选状态并立即拍一批 | F1 关闭、F2 半开、F3 全开、F4 无门 |
| 只选标签 | 1 关闭、2 半开、3 全开、4 无门 |
| 按当前标签拍一批 | B |
| 提前结束并筛选已采帧 | B 或 Esc |
| 新实体门或背景编号 | N |
| 撤回本次最近一张 / 最近一批剩余图片 | Z / X，移入 review |
| 原始单拍 / 开关定时连拍 | 空格 / R |

如果笔记本的 F 键控制音量或亮度，可以配合 Fn 使用，也可以按数字键后按 B。编辑编号时快捷键暂停，按 Enter 或单击预览区恢复。切换编号、门型、状态和相机时会按原标签结算已有批次。误标一整批请在下一次拍摄前按 X。撤回只影响当前采集目录，已经导出的旧快照不会跟着变，请使用最新快照。

### 在光照受限的地方怎么拍

- 时间很少时选 4 秒。常规用 8 秒，缓慢向左、正面、右侧移动，变换角度时短暂停稳。大范围取景可以选 12 或 16 秒。四档最多分别保留 6、12、18、24 张。相机请求 30 Hz，程序从新鲜预览帧中抽样，实际帧数随设备而变。静止画面可能只留下 1 张。
- 介意反光时偏转一点拍摄角度，尽量让门边和把手可见。低照度时先等画面稳定，放慢移动速度。玻璃门可多拍门框，卷帘门要保留帘底位置。相机高度与俯仰角尽量贴近机器狗实际安装方式。
- 每帧按中心区域亮度、黑白像素占比、对比度和多尺度边缘清晰度筛选。可用的暗光图仍会保留。候选按时间段择优，用标准化灰度缩略图去掉近重复。每批会对照同一编号、门型和状态最近 60 张，导出时再对照全部同编号同状态的入选图。
- 批拍只保存入选原图，不保存完整视频。若全批都被质量规则拒绝，质量分最高的 1 张会进入 review/quality，建议按提示补拍。全为重复则不额外存图。原图保留实拍明暗，没有统一提亮。空格单拍可手动留底，导出时仍会重新筛选。
- 低纹理、反光、噪声都可能影响分数。自动质量判断不能确定这扇门的状态，也不能识别错误的实体编号。高价值场景建议现场抽查几张。

### 自动划分结果

| 目录或文件 | 内容 |
| --- | --- |
| photos/编号/门型/状态 | 现场 JPG 和对应的 JSON，保留原始分辨率 |
| batch_logs | 各批的采样数、保留数和未选原因 |
| review | 已撤回与待复核的素材，排除在训练集外 |
| datasets/pending_时间 | 数据尚不齐，生成报告和候选分组，不导出空的训练集 |
| datasets/ready_时间/square4 | 可供四分类训练使用的 224×224 PNG，包含 train、val、test 三个目录 |
| summary.txt、report.json | 各集合状态、门型数量，缺项与实体编号覆盖 |
| manifest.csv、excluded.csv | 入选清单和排除原因，可回溯到源文件 |
| datasets/split_map.json | 首次完整导出后固定编号归属，后续补拍沿用 |

按实体编号分组，尽量接近 70% 训练、15% 验证、15% 测试。优先保证同一实体不跨组以及三组都具备四种状态。样本少、编号间照片数不均或已锁定编号时比例会偏离。每种状态至少需要 3 个不同的有效实体编号，背景也至少需要 3 个不同地点的编号。达到这个数量仍须检查各集合覆盖情况。

如果报告提示缺样本，优先补拍缺少的状态和独立地点，不能用复制图片或给同一扇门换编号填补。ready 只说明已生成符合目录规则的数据，仍需人工抽查标签与代表性。所有结果写入新快照，不覆盖源图或历史导出。导出会额外占用磁盘空间。

### 源码测试与重新导出

在安装了 tools/requirements-capture.txt 的 Python 环境中，从项目根目录执行以下命令。只重新导出时无需相机。指定的目录应为 photos 的上一级。

```bash
python tools/check_capture.py
python tools/collect_doors.py --export-only --out "$HOME/Pictures/DoorCapture"
```

`training/import_doors.py` 仍保留给需要自己指定验证与测试编号的用户。自动导出后无需重复运行该脚本。

## 5. 如何采出可用的数据

以机器狗实际安装高度与俯仰角为准。先测量镜头中心离地高度、朝向、画面裁切，把 D435 固定在同高度的支架上或直接固定在静止的机器狗上，用笔记本电脑看预览。不要全程用人眼高度俯拍。先采一个小批次，检查图片与标签，确认后再批量采集。

| 门型 | 关闭 | 半开 | 全开 | 特意覆盖 |
| --- | --- | --- | --- | --- |
| 普通房间门 room | 门扇贴合门框 | 有明显缝隙，仍有门扇挡在开口内 | 开至正常开启终点 | 深浅色、木门、金属门、内外开 |
| 玻璃门 glass | 玻璃板闭合，即使能看见后方 | 只开启部分宽度 | 玻璃板移开或旋转至正常终点 | 边框、把手、贴纸、反射、背光、昼夜 |
| 卷帘门 shutter | 帘底落地 | 帘底离地且仍挡住部分开口 | 完全卷起且门洞可辨 | 室内外亮差、金属反光、不同提升高度 |
| 背景 background | — | — | — | 空墙、橱窗、非门玻璃、柜子、广告牌、楼梯、无门走廊 |

- **状态以现场观察为准**。半开可以覆盖四分之一、二分之一和四分之三开度。透明不等于全开。门洞仍可辨的全开门也属于 open。看不清、门只露出边角、多人遮挡或多门状态冲突的画面先放复核区，不要猜标签。
- 每扇门建议覆盖约 1、2、3、5 米的可用距离，正面、左右约 20° 和 40°。兼顾近景、远景、中心与偏画面边缘，按现场空间取舍。适当保留符合实机状况的轻微运动模糊、斜视和低照度。避免拍入人脸、工牌及隐私信息。卷帘门仅从安全位置拍摄已稳定的状态。
- **第一轮建议目标**为每种门型 10 扇不同的门，每扇每个状态筛选 20 张有区别的图，共约 1,800 张有门图，再取约 600 张多场景无门整图。可先每类选 2 扇试采，核对后再扩大规模。数量只是起点，优先增加地点、实体门和光照多样性。
- 每张图只设一个主要目标。当前模型是整图分类器，无法同时标出多扇门的位置。后续如需在走廊内逐扇识别，需补标门框并训练检测模型。

## 6. 可选方式 · 手动指定分组

保留原照片与 JSON，整理时两者一起移动。训练集、验证集、测试集建议按楼栋或实体门整体分配，约 70% / 15% / 15%。同一实体门的相邻帧和不同日期照片都应留在同一组。下面是命令示例，改成自己的目录与编号，未指定的编号归入训练集。

```bash
python3 training/import_doors.py "$HOME/Pictures/DoorCapture" door_dataset \
  --val R08 G08 S08 BG08 --test R10 G10 S10 BG10
```

脚本只扫描 photos，核对图片与标签的一致性，要求三个集合都有四个状态且编号互斥。输出到新目录，拒绝覆盖已有训练集。在独立训练工作副本中可用全新的 training/square4 作为输出，再按训练说明运行 fit.py door。原 evaluate.py 的门分支专用 DeepDoors2，不能直接作为现场测试脚本。请独立统计门型、状态、楼栋和无门误报。

## 7. 两大类图标与原结果接口

| 大类 | 编号 | 模型返回 | 含义 | 参考图 |
| --- | --- | --- | --- | --- |
| alarm 报警通信 | 3-01 | fire_call_point | 消防按钮 | ![按钮](../training/icons/3-01.png) |
| alarm | 3-02 | fire_alarm | 发声警报器 | ![发声警报器](../training/icons/3-02.png) |
| alarm | 3-03 | fire_alarm_telephone | 火警电话 119 | ![火警电话](../training/icons/3-03.png) |
| alarm | 3-04 | fire_telephone | 消防电话 | ![消防电话](../training/icons/3-04.png) |
| evacuation 疏散开门 | 3-05 | exit_sign | 安全出口 | ![左](../training/icons/3-05_L.png) ![右](../training/icons/3-05_R.png) |
| evacuation | 3-06 | slide_door | 滑动开门 | ![左](../training/icons/3-06_L.png) ![右](../training/icons/3-06_R.png) |

左右两个版本保留为独立文件，本版分类合并方向。大类名是本工程的分组。模型还有 other 干扰类，不发布其结果。

- /door_state 和 /fire_signs 沿用原消息。旧 5 类针对上一版标牌样式。/fire_icons 为新增 vision_msgs/msg/Detection2DArray，保存类别、分数、原图像素框及原图时间戳。新旧模型可能同时报出出口或相关按钮，不能简单相加计数。
- Python 的 `door, signs = reader.latest()` 仍返回两项。调用 `icons = reader.latest_icons()` 获取图标。None 表示没有新消息，空列表表示正常处理但未检出。有目标时每项包含 group、label、score、cx、cy、width、height。运行 examples/read_topics.py 即可查看。
- 检测流程先按红绿颜色找候选框，再将每块区域缩放到 64×64，送入轻量 CNN。在 config/trained.yaml 中默认最短边 24 像素、最多处理 12 个候选区域、得分阈值 0.85、同类 NMS 0.35。过小、褪色、逆光、反光、过曝、颜色相连或遮挡时可能漏检。颜色相近的非消防图案可能误报。没有真实场景检测精度数据。
- 离线回放已验证图标到输出消息的流程。图标素材与验证图同源，不能据此验收消防功能。建议下一轮采集各类真实标牌及红绿干扰物，按场地独立评估候选框召回和最终分类。不可依赖本模型判断通行、执行疏散或控制机器狗。
