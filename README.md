# my_vision_pkg

ROS 2 Humble 的 ament_python 视觉推理包。默认运行两个 CPU 推理节点和一台模拟相机。无需权重或相机，不发布运动指令。**看到 MOCK 日志时，输出仅供联调，不能据此判断真实场景。**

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
sudo apt-get install -y git python3-colcon-common-extensions python3-numpy python3-pytest python3-opencv ros-humble-vision-msgs ros-humble-ros2launch ros-humble-ros2topic
mkdir -p ~/ros2_ws/src
git clone https://github.com/IceBerrggg/my_vision_pkg.git ~/ros2_ws/src/my_vision_pkg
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
python -m conda create --yes --prefix "$env:LOCALAPPDATA\Temp\zzx-humble" --override-channels -c conda-forge -c robostack-humble --solver libmamba python=3.12 ros-humble-ros2launch ros-humble-ros2topic ros-humble-rmw-cyclonedds-cpp ros-humble-rclpy ros-humble-vision-msgs ros-humble-sensor-msgs colcon-common-extensions numpy pytest "setuptools<80"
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

编辑 `config/vision.yaml`。全局 image_topic 同时作用于三个节点。各推理节点分别配置 output_topic、model_path。门节点的 vote_window 须为正整数，max_hz 为正浮点数，超过 10 仍按 10 执行。消防 confidence_threshold 默认 0.25，nms_threshold 默认 0.45，均为 [0,1] 范围的浮点数。相机可设置 publish_hz、frames_per_scene 和 frame_id。

在工作空间根目录执行以下命令直接读取源配置，修改后重启即可。使用默认启动命令时，先重新构建以更新安装目录的配置。

```bash
ros2 launch my_vision_pkg vision.launch.py config_file:="$PWD/src/my_vision_pkg/config/vision.yaml"
```

接入已有相机时关闭模拟相机。关闭相机模拟与选择模型相互独立，缺权重时仍会发布模拟结果。

```bash
ros2 launch my_vision_pkg vision.launch.py use_mock_camera:=false
```

## 替换模型

本工程只做推理。默认 model_path 为空。要加载 ONNX，使用带 DNN 的 OpenCV，例如在隔离 Python 环境安装 `python -m pip install opencv-python-headless==4.11.0.86`。已有可用的 cv2 时无需重复安装。路径使用绝对路径或以 ~/ 开头，Windows 建议用正斜杠。两个模型均使用 CPU，输入为 RGB、NCHW、float32、像素值除以 255。

| 模型 | 预处理 | 单输出约定 |
| --- | --- | --- |
| 门 | 直接缩放至 224×224 | 顺序 closed、semi-open、open。3 个概率或 logits，非概率向量经 softmax |
| 消防 | 等比例缩放后用 114 居中填充至 640×640 | YOLOv8 的 [1,9,N] 或 YOLOv5 的 [1,N,10]，也支持转置，导出时关闭内置 NMS |

消防每个候选依次为输入像素坐标 cx、cy、w、h，可选的 objectness 和五个类别概率。顺序固定为 fire_hydrant、extinguisher、exit_sign、alarm_button、emergency_light。取最高类别概率，有 objectness 时再乘以它。输出框还原到原图坐标。其他模型格式需要调整 model_wrapper.py。

模型路径为空、文件不存在、OpenCV 不可用或模型加载失败时，相应节点记录警告并降级到 mock。已加载模型推理失败或图像格式错误时丢弃当前帧，错误日志最多每 5 秒一次，下帧继续尝试。更换权重后重启。

## 测试

在已加载工作空间环境的终端中，进入 ~/ros2_ws 后执行。

```bash
colcon test --packages-select my_vision_pkg --event-handlers console_direct+
colcon test-result --verbose
```

单独验证不依赖 ROS 的逻辑可在包根目录执行 `python -m pytest -q test/test_models.py`。
