# my_vision_pkg

ROS 2 Humble 的 ament_python 视觉推理包。v0.4.0 实验版随包提供三份 CPU ONNX 权重，不发布运动指令。默认保留无相机的 mock 联调模式。

从旧版升级建议先备份本包的构建和安装目录，避免入口冲突。参见[手册第 3 节](docs/guide.md)。

## DoorCapture 0.5 · 笔记本快速采集

[采集操作与自动划分说明](docs/field.md) · [程序](tools/collect_doors.py) · [筛选和分组](tools/batch_tools.py)

用 F1 到 F4 选择状态并批拍，默认 8 秒选至多 12 张。结束后自动检查质量并按实体编号划分 train、val、test。素材不足会列出缺失状态。采集工具更新不改变 ROS 节点、模型和话题。

## v0.4.0 · D435 和现场采集

**[升级命令、D435 实机与离线回放、门采集方案、图标对照表](docs/field.md)**

* D435 驱动和三个推理节点一起启动用 `ros2 launch my_vision_pkg d435.launch.py`，只用彩色图像。已有相机驱动时传 `start_driver:=false image_topic:=/camera/camera/color/image_raw` 并按实际话题调整。
* [笔记本电脑采集工具](tools/collect_doors.py) 支持 D435、USB 和演示，按普通房间门、玻璃门、卷帘门与背景标记。门状态仍为四分类，尚未用新现场照片重训。
* 原 /fire_signs 五类保留。新增 /fire_icons 输出两组 6 类图标，初步分类器基于 8 张参考图。默认实机开启，若只需要旧输出可传 `use_icons:=false`。仅有同源增强集验证。注意真实相机和机器狗尚未验收。

**从这里开始** · [工程详解与实机接线指南](docs/guide.md) · [Python 订阅结果](examples/read_topics.py) · [直接调用模型](examples/direct_camera.py)

门状态自 v0.3.0 新增第四类 `no_door`（画面未见门），保留原有三个类别编号。消息结构不变。更新时请同时更新程序和权重，旧三分类模型不能生成第四类。下游要单独处理 `no_door`、结果超时和消防空数组。

| 模式 | 启动参数 | 配置 |
| --- | --- | --- |
| 模拟图像与模拟输出 | 默认 | [vision.yaml](config/vision.yaml) |
| 已有相机话题与训练权重 | `use_mock_camera:=false` | [trained.yaml](config/trained.yaml) |
| OpenCV 直连 USB 与训练权重 | `use_mock_camera:=false camera_index:=0` | [trained.yaml](config/trained.yaml) |

门分类用 DeepDoors2 真实 RGB 图微调，无门样本来自标注框外背景裁剪。消防标牌用中文合成样本微调。**尚未通过机器狗真实现场验证。请勿据此控制运动或判断消防安全。** 详见 [模型说明、测试结果和限制](models/README.md) 及 [训练记录](training/README.md)。

## 在 PC 上运行

仓库根目录就是 ROS 包，放在 `~/ros2_ws/src/my_vision_pkg`。mock 模式仅需 ROS 依赖和 NumPy。按操作系统选择以下步骤。

### Ubuntu 22.04 LTS（Bash）

本节使用 Ubuntu 22.04（Jammy）和系统 Python。用 `cat /etc/os-release` 确认版本。其他 Ubuntu 版本请勿混用 Jammy 软件源。若激活了 Conda，先退出环境。

**1. 安装 ROS 2 Humble**。若已有 `/opt/ros/humble/setup.bash`，跳到第 2 步。新系统先更新系统包，尤其是 systemd 和 udev。以下命令参考 [ROS 官方安装说明](https://docs.ros.org/en/humble/Installation/Ubuntu-Install-Debs.html) 和 [软件源配置](https://github.com/ros2/ros2_documentation/blob/humble/source/Installation/_Apt-Repositories.rst)。

```bash
sudo apt update
sudo apt upgrade
sudo apt install -y curl ca-certificates software-properties-common
sudo add-apt-repository -y universe
locale charmap
```

如果最后一行没有显示 UTF-8，在当前终端运行 `export LANG=C.UTF-8 LC_ALL=C.UTF-8`。下面的命令仅在 Jammy 上配置 ROS 官方软件源。

```bash
(
  set -e
  . /etc/os-release
  [ "$ID" = ubuntu ] && [ "$VERSION_CODENAME" = jammy ] || { echo "Ubuntu 22.04 required"; exit 1; }
  base=https://github.com/ros-infrastructure/ros-apt-source/releases
  url=$(curl -fsSL -o /dev/null -w '%{url_effective}' "$base/latest")
  ver=${url##*/}
  tmp=$(mktemp -d)
  curl -fsSL "$base/download/$ver/ros2-apt-source_${ver}.jammy_all.deb" -o "$tmp/ros2-apt-source.deb"
  sudo dpkg -i "$tmp/ros2-apt-source.deb"
  sudo apt update
  sudo apt install -y ros-humble-ros-base
)
```

**2. 安装依赖并下载代码**。已有源码时跳过 git clone，不要重复嵌套包目录。若从 ZIP 手动解压，确认 `~/ros2_ws/src/my_vision_pkg/package.xml` 存在。

```bash
sudo apt-get update
sudo apt-get install -y git python3-colcon-common-extensions python3-numpy python3-pytest python3-opencv ros-humble-vision-msgs ros-humble-ros2launch ros-humble-ros2run ros-humble-ros2topic
mkdir -p ~/ros2_ws/src
git clone https://github.com/IceBerrggg/my_vision_pkg.git ~/ros2_ws/src/my_vision_pkg
```

要运行训练权重，建议在 Ubuntu 22.04 的系统 Python 下为当前用户安装 CPU 运行库并核对校验和。仅运行 mock 时可以跳过。

```bash
sudo apt install -y python3-pip
cd ~/ros2_ws/src/my_vision_pkg
python3 -m pip install --user -r requirements.txt
python3 -c "import cv2, onnxruntime; print(onnxruntime.get_available_providers())"
(cd models && sha256sum -c SHA256SUMS)
```

**3. 构建并启动**。在终端一执行，保持运行。默认启用模拟相机。

```bash
source /opt/ros/humble/setup.bash
cd ~/ros2_ws
colcon build --packages-select my_vision_pkg
source install/setup.bash
ros2 launch my_vision_pkg vision.launch.py
```

**4. 验证话题**。另开终端二，分别读取一条消息。去掉 `--once` 可持续观察，按 Ctrl+C 结束。

```bash
source /opt/ros/humble/setup.bash
cd ~/ros2_ws
source install/setup.bash
ros2 topic echo /door_state --once
ros2 topic echo /fire_signs --once
```

如果无输出，在终端二执行 `ros2 node list`，应看到 /mock_image_publisher、/door_state_node 和 /fire_sign_node。检查两个终端的 ROS_DOMAIN_ID 是否一致，并查看终端一的日志。启动时出现 MOCK 警告符合无权重模式的预期。

### Windows PC（RoboStack 临时环境）

如果使用下方 Conda 命令创建的 RoboStack Humble 环境，请在新开的 PowerShell 窗口执行。辅助脚本会为当前窗口设置独立的 DLL 搜索路径和本机 ROS 通信环境（域 71）。关闭窗口即可恢复。请使用允许执行本地脚本的终端。

终端一。

```powershell
Set-Location ~/ros2_ws
. .\src\my_vision_pkg\scripts\use_humble.ps1
colcon build
. .\install\local_setup.ps1
ros2 launch my_vision_pkg vision.launch.py
```

终端二。

```powershell
Set-Location ~/ros2_ws
. .\src\my_vision_pkg\scripts\use_humble.ps1
. .\install\local_setup.ps1
ros2 topic echo /door_state --once --no-daemon
ros2 topic echo /fire_signs --once --no-daemon
```

如果临时目录被清理，可在装有 Conda 的 PowerShell 中重新创建环境。此步骤需要联网，mock 不需要 OpenCV。

```powershell
python -m conda create --yes --prefix "$env:LOCALAPPDATA\Temp\zzx-humble" --override-channels -c conda-forge -c robostack-humble --solver libmamba python=3.12 ros-humble-ros2launch ros-humble-ros2run ros-humble-ros2topic ros-humble-rmw-cyclonedds-cpp ros-humble-rclpy ros-humble-vision-msgs ros-humble-sensor-msgs colcon-common-extensions numpy pytest "setuptools<80"
```

### Windows PC（已有其他 Humble 环境）

在已激活 Humble 的 PowerShell 中执行。需要 `vision_msgs`、`sensor_msgs`、`std_msgs`、`rclpy`、`ros2launch`、`ros2topic`、colcon 和 NumPy。两个终端应使用同一套 Python 和 ROS 环境。

```powershell
Set-Location ~/ros2_ws
colcon build
. .\install\setup.ps1
ros2 launch my_vision_pkg vision.launch.py
```

第二个终端。

```powershell
Set-Location ~/ros2_ws
. .\install\setup.ps1
ros2 topic echo /door_state --once
ros2 topic echo /fire_signs --once
```

## 预期结果

默认相机发布 640×360 的 bgr8 图，每 30 帧切换场景。门板宽度表示门状态，色块和条纹表示标志类别。输入为 `/camera/image_raw`（sensor_msgs/msg/Image），支持 bgr8、rgb8 和 mono8。订阅使用 best effort，队列深度 1，来不及处理时优先取新帧。

* `/door_state`（std_msgs/msg/String）的 data 是 JSON，例如 `{"state":"closed","confidence":0.95,"stamp":{"sec":123,"nanosec":0}}`。按单调时钟限制推理最高 10 Hz。累计 5 个有效推理帧后，每次滑动一帧，取票数最多的状态。平票时取并列者中最近出现的状态。confidence 是窗口内投给该状态的各帧置信度均值，stamp 来自最新帧。限频和异常跳帧不计入窗口。
* `/fire_signs`（vision_msgs/msg/Detection2DArray）保留输入 header。查看 `detections[0].results[0].hypothesis` 的 class_id 和 score。默认 mock 每帧一个框，中心 (500, 135)，宽 120、高 90，置信度 0.90。真实检测或阈值过滤后可以是空数组。按类别执行 NMS。
* 首帧门结果需要等待窗口填满。输入与上限均为 10 Hz 时，调度抖动可能使实际推理频率低于 10 Hz。

## 改参数和接相机

编辑 `config/vision.yaml`。全局 image_topic 同时作用于参与的节点。各推理节点分别配置 output_topic、model_path。门节点的 vote_window 须为正整数，max_hz 为正浮点数，超过 10 仍按 10 执行。消防 confidence_threshold 默认 0.25，nms_threshold 默认 0.45，均为 [0,1] 范围的浮点数。相机可设置 publish_hz、frames_per_scene 和 frame_id。

在工作空间根目录执行以下命令直接读取源配置，修改后重启即可。使用默认启动命令时，先重新构建以更新安装目录的配置。

```bash
ros2 launch my_vision_pkg vision.launch.py config_file:="$PWD/src/my_vision_pkg/config/vision.yaml"
```

### 使用训练权重

先停止 mock 启动进程。Windows 用户需在使用的 Humble 环境安装 `onnxruntime==1.20.1` 和 OpenCV。以下两种来源选一种，每个终端都加载环境。

普通 USB 摄像头直接运行，不再单独打开相机驱动。

```bash
source /opt/ros/humble/setup.bash
source ~/ros2_ws/install/setup.bash
ros2 launch my_vision_pkg vision.launch.py use_mock_camera:=false camera_index:=0
```

已有相机驱动或 rosbag 发布原始图像时，改用下面命令。其他输入话题可在启动命令末尾加 `image_topic:=/front/image_raw`。

```bash
source /opt/ros/humble/setup.bash
cd ~/ros2_ws
source install/setup.bash
ros2 topic info /camera/image_raw
ros2 launch my_vision_pkg vision.launch.py use_mock_camera:=false
```

启动日志应有三条 `Loaded ONNX on CPU`。要定制输入和阈值，请修改 `config/trained.yaml`，重新构建或在上述启动命令末尾追加 `config_file:="$HOME/ros2_ws/src/my_vision_pkg/config/trained.yaml"`。真实模式强制关闭模拟降级。超过 vote_gap_sec（默认 2 秒）没有有效门预测，再来图像时清空投票窗口。

第二个终端读取识别结果，按 Ctrl+C 结束。

```bash
source /opt/ros/humble/setup.bash
source ~/ros2_ws/install/setup.bash
ros2 run my_vision_pkg vision_reader
```

## 替换模型

推理优先使用 ONNX Runtime CPU，未安装时尝试 OpenCV DNN。OpenCV 也用于图像预处理。可用绝对路径、以 ~/ 开头的路径或 `package://my_vision_pkg/models/` 下的文件，Windows 建议用正斜杠。三个模型均使用 RGB、NCHW、float32、像素值除以 255。

| 模型 | 预处理 | 单输出约定 |
| --- | --- | --- |
| 门 | 直接缩放至 224×224 | 顺序 closed、semi-open、open、no_door。4 个概率或 logits，非概率向量经 softmax |
| 消防 | 等比例缩放后用 114 居中填充至 640×640 | YOLO11 / YOLOv8 的 [1,9,N] 或 YOLOv5 的 [1,N,10]，也支持转置，导出时关闭内置 NMS |

图标模型的输入和类别顺序见 [D435 说明](docs/field.md)。

消防每个候选依次为输入像素坐标 cx、cy、w、h，可选的 objectness 和五个类别概率。顺序固定为 fire_hydrant、extinguisher、exit_sign、alarm_button、emergency_light。取最高类别概率，有 objectness 时再乘以它。输出框还原到原图坐标。其他模型格式需要调整 model_wrapper.py。

权重加载失败时，默认演示配置记录警告并降级到 mock，trained.yaml 则记录错误并暂停相应节点输出。已加载模型推理失败或图像格式错误时丢弃当前帧，错误日志最多每 5 秒一次，下帧继续尝试。更换权重后重启。

## 测试

在已加载工作空间环境的终端中，进入 ~/ros2_ws 后执行。

```bash
colcon test --packages-select my_vision_pkg --event-handlers console_direct+
colcon test-result --verbose
```

单独验证不依赖 ROS 的逻辑可在包根目录执行 `python -m pytest -q test/test_models.py`。
