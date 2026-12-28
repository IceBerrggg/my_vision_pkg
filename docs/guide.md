# 从相机到识别结果

my_vision_pkg  ·  v0.4.0 实验版  ·  ROS 2 Humble  ·  Python / CPU

**[D435 启动、笔记本电脑采集与两组图标识别请看新版现场手册](field.md)**。本篇讲解原有两条识别流程，实机默认还会启动 icon_node。

这份手册用一台接了摄像头的 Ubuntu 22.04 电脑做例子。先让你看到结果，再讲每段程序怎样工作，最后讲怎么把它接入自己的巡检程序。机器狗的具体计算平台尚未确定，因此这里采用通用 ONNX 运行方式。

> **先记住两件事。** 相机只打开一次。已经有驱动发送图像，就直接订阅它。模型说 `no_door` 只代表这一帧或最近几帧看起来没有门，前面可能正是一堵墙。所有输出仅供观察和联调。

## 01 · 先选一条路线

| 你手里的条件 | 谁提供图像 | 启动方式 |
| --- | --- | --- |
| 没有摄像头，想知道 ROS 是否能跑 | 工程自己画一张示意图 | 第 4 节，默认启动 |
| 普通 USB 摄像头，没有 ROS 驱动 | 工程中的 usb_camera | 第 5 节，指定 camera_index |
| 机器狗或深度相机已有 ROS 驱动 | 厂商节点发送彩色原图 | 第 6 节，指定 image_topic |
| 已经在 Python 里拿到了 OpenCV 图像 | 你自己的代码 | 第 9 节，直接调用 predict |
| 只想让现有业务程序拿到结果 | 只订阅结果，无需再开相机 | 第 7、8 节 |

**最终建议**。机器狗已有相机驱动时，优先用第 6 节加第 8 节。这样换一台相机只需改图像话题，巡检程序依然接收相同格式的门状态和标牌框。

## 02 · 把 ROS 2 当成多个小程序之间的通信工具

相机负责拍照，门程序判断整幅画面里的门状态，消防程序找标牌并给出位置。它们可以分别启动，只要对图像发到哪里、收到什么格式达成一致。下面每根箭头的方向就是数据流向。

```text
USB 摄像头 → usb_camera ─┐
已有相机驱动 ────────────┼── 三选一
模拟图像发布器 ──────────┘
                        ↓
               /camera/image_raw
                  ↙           ↘
       door_state_node       fire_sign_node
           门四分类               标牌检测
            5 帧投票              过滤重复框
               ↓                  ↓
          /door_state         /fire_signs
                  ↘           ↙
           vision_reader 或你的巡检程序
```

两个推理节点并行订阅同一条图像流。门节点拿到一张图，消防节点仍能收到它。消防处理得慢一些时，门节点也不必等它。两条结果流可以有不同的速度。

| 术语 | 直白解释 | 在本工程中对应什么 |
| --- | --- | --- |
| 工作空间 workspace | 放源码和编译结果的总目录 | ~/ros2_ws |
| 包 package | 按 ROS 约定整理的一组代码和文件 | my_vision_pkg |
| 节点 node | 正在干一件事的程序单元 | door_state_node |
| 话题 topic | 一条有名字的数据通道 | /door_state |
| 消息 message | 经通道传送的一份数据 | 一张图片或一份结果 |
| 发布 publish | 把新消息发到指定通道 | 相机发图片 |
| 订阅 subscribe | 告诉 ROS 自己想接收哪条通道 | 两个节点都要原图 |
| 回调 callback | 收到新消息后自动运行的函数 | on_image 收到图就做一次处理 |
| spin | 等待并分发消息、定时器事件 | 没有它，回调不会持续执行 |
| 参数 parameter | 启动时可修改的设置 | 阈值、模型地址、图像话题 |
| launch | 把一组程序按配置一起启动 | vision.launch.py |
| colcon | 把包整理到可运行的位置 | colcon build |
| source | 让当前终端知道去哪里找 ROS 和你的包 | source install/setup.bash |
| QoS | 消息怎么交付、排队几张、是否重传 | 图像队列深度 1，优先处理新帧 |
| 时间戳 stamp | 标记这条数据对应哪个时刻 | 结果沿用图像消息里的时间 |
| frame_id | 这张图来自哪个相机坐标系 | usb_camera，和第几帧无关 |

相机图像使用 best effort，允许丢帧。队列深度 1 表示上次还没处理完时，尽量只留一张新图等着。它不能消除摄像头驱动内部的缓冲。结果按默认可靠模式发布，工程的读取器各保留最新一条。了解更多可看 [ROS 2 发布订阅示例](https://github.com/ros2/ros2_documentation/blob/humble/source/Tutorials/Beginner-Client-Libraries/Writing-A-Simple-Py-Publisher-And-Subscriber.rst) 和 [QoS 兼容表](https://github.com/ros2/ros2_documentation/blob/humble/source/Concepts/Intermediate/About-Quality-of-Service-Settings.rst)。

## 03 · 第一次安装、更新和编译

以下命令用 Bash。检查系统版本，确认已安装 ROS 2 Humble。没有 /opt/ros/humble/setup.bash 时，先按 [仓库 README 的系统安装章节](https://github.com/IceBerrggg/my_vision_pkg#readme) 安装。Windows 使用仓库中的 PowerShell 步骤。不要直接把 Windows 的 build 和 install 文件夹复制到 Ubuntu。

```bash
cat /etc/os-release
source /opt/ros/humble/setup.bash
echo "$ROS_DISTRO"
which python3
sudo apt update
sudo apt install -y git python3-pip python3-opencv python3-numpy python3-pytest \
  python3-colcon-common-extensions ros-humble-vision-msgs ros-humble-ros2launch \
  ros-humble-ros2topic ros-humble-ros2run v4l-utils
```

首次下载运行这一组。这里把仓库直接放到 src 下，不需要再套一层 ros2_ws。

```bash
mkdir -p ~/ros2_ws/src
git clone https://github.com/IceBerrggg/my_vision_pkg.git ~/ros2_ws/src/my_vision_pkg
```

已经通过 Git 克隆的用户只运行下面这组更新命令。先检查当前分支和改动，保留自己的相机配置。若目录来自 ZIP，请备份原目录后将新版放在同一位置，避免同一个工作空间内同时存在两个同名包。

```bash
cd ~/ros2_ws/src/my_vision_pkg
git status --short --branch
git switch main
git pull --ff-only
```

**从旧版升级时额外做一次**。旧版生成的 Python 入口信息可能导致新增命令报 StopIteration。若用的是默认分包安装方式，先停掉节点，在没有加载旧工作空间的新终端备份本包构建产物。此命令保留源码和其他包。全新安装跳过这一步。

```bash
cd ~/ros2_ws
backup=$(mktemp -d "$HOME/vision-build-backup.XXXXXX") && (
  set -e
  for name in build install; do
    if [ -d "$name/my_vision_pkg" ]; then
      mv "$name/my_vision_pkg" "$backup/$name"
    fi
  done
  echo "$backup"
)
```

接下来安装 CPU 推理依赖，检查两份模型是否下载完整。训练用的 PyTorch 不用装到机器狗。避免在另一个 Conda 环境里调用系统 ROS。

```bash
source /opt/ros/humble/setup.bash
cd ~/ros2_ws/src/my_vision_pkg
python3 -m pip install --user -r requirements.txt
python3 -c "import cv2, rclpy, onnxruntime as ort; print(ort.get_available_providers())"
(cd models && sha256sum -c SHA256SUMS)
cd ~/ros2_ws
colcon build --packages-select my_vision_pkg
source install/setup.bash
ros2 pkg prefix my_vision_pkg
ros2 pkg executables my_vision_pkg
```

三个模型的校验结果都应为 OK。可执行程序应包括 door_state_node、fire_sign_node、mock_image_publisher、usb_camera、icon_node 和 vision_reader。安装目录里的模型是构建时复制进去的，改过源码、默认配置、权重或启动文件后请重新构建、重新加载环境、重启节点。

**每次新开终端**都先执行这两行。下文只写各终端额外需要执行的命令。

```bash
source /opt/ros/humble/setup.bash
source ~/ros2_ws/install/setup.bash
```

## 04 · 无相机先把通信跑通

终端 A 运行下面一条，保持它开启。

```bash
ros2 launch my_vision_pkg vision.launch.py
```

终端 B 查看节点、话题和实际输出。

```bash
ros2 node list
ros2 topic list -t
ros2 run my_vision_pkg vision_reader
```

默认每秒画 10 张图，每 30 张图切换一次场景。门依次显示关闭、半开、全开、无门。消防标牌用不同色块表示。等一个完整周期约 12 秒即可看到四种门状态。默认 MOCK 日志正常。这个实验只验证节点启动、图像传递、投票和读取结果。

**切换真实相机前**，在终端 A 按 Ctrl+C 停掉演示。如果同一话题还有模拟发布器，真实和模拟画面可能交替出现。可保留终端 B 的读取器，它会在收不到新结果时显示 waiting/stale。

## 05 · 普通 USB 摄像头接入

把摄像头接入 Ubuntu。关闭可能正在占用它的浏览器或相机软件。先看系统是否识别设备。

```bash
v4l2-ctl --list-devices
ls -l /dev/video*
v4l2-ctl -d /dev/video0 --list-formats-ext
```

同一摄像头可能显示多个设备，其中有的只输出附加信息。优先选择能列出图像格式、尺寸和帧率的彩色设备。以第一台相机为例，终端 A 执行：

```bash
ros2 launch my_vision_pkg vision.launch.py use_mock_camera:=false camera_index:=0
```

这里的 0 是 OpenCV 设备编号。Linux 下通常对应 /dev/video0，实际映射取决于系统后端。若另一台相机可用，按实测修改数字。程序会启动 usb_camera 和两个推理节点。相机读帧失败后释放设备，约 2 秒后重试。不会自动退回模拟结果。

终端 B 用下面的命令确认图像确实在流动。hz 会持续运行，观察几秒后按 Ctrl+C。

```bash
ros2 topic info /camera/image_raw -v
ros2 topic hz /camera/image_raw
```

默认应有一个图像发布者和三个推理订阅者。图像查看工具也会增加订阅者数量。若安装了 rqt_image_view，可以用 `ros2 run rqt_image_view rqt_image_view` 选择相机话题，先确认没有黑屏、镜头倒置或明显延迟。

## 06 · 已有机器狗或深度相机驱动

先按厂商方法启动相机。此时摄像头已被驱动打开，请不要再给本工程传 camera_index。在另一终端列出实际话题。

```bash
ros2 topic list -t
```

找类型为 sensor_msgs/msg/Image 的彩色原图。假设找到 /front/color/image_raw，先检查类型和编码，再把同一个名字交给工程。

```bash
ros2 topic type /front/color/image_raw
ros2 topic info /front/color/image_raw -v
ros2 topic echo /front/color/image_raw --once --field encoding --qos-reliability best_effort
ros2 launch my_vision_pkg vision.launch.py use_mock_camera:=false image_topic:=/front/color/image_raw
```

上面的名字是例子，必须换成你机器上看到的名字。如果恰好为 /camera/image_raw，可以省略 image_topic。输入支持 bgr8、rgb8、mono8。优先选彩色。压缩 JPEG 的 CompressedImage、深度图 16UC1 或 32FC1、点云 PointCloud2 不能直接接入。需要先让驱动输出彩色原图，或另行解压转换。

如果直接使用机器狗相机 SDK，回调里已经有一张 BGR 图，可参照 usb_camera.py 拼成 Image 消息，或者按第 9 节直接处理。不要把厂商的 H.264 码流直接当作像素数组。

## 07 · 怎样看懂结果

终端 B 可以分别只读一条消息，或者直接启动汇总显示器。

```bash
ros2 topic echo /door_state --once
ros2 topic echo /fire_signs --once
ros2 run my_vision_pkg vision_reader
```

**门状态**。外层是 std_msgs/msg/String，里面的 data 是一段 JSON 文本。下面为字段示例。

```json
{"state":"no_door","confidence":0.91,"stamp":{"sec":1700000000,"nanosec":125000000}}
```

| 值 | 推荐显示文字 | 不能从中推断的事 |
| --- | --- | --- |
| closed | 门关闭 | 门是否上锁 |
| semi-open | 门半开 | 开口的实际宽度 |
| open | 门全开 | 地面无障碍或可以通过 |
| no_door | 画面未见门 | 前方是空地 |
| waiting/stale | 暂无新结果 | 不属于模型类别，不能当成无门 |

confidence 是窗口里投给获胜类别的那些帧的平均分，不是投票占比，也不保证等于真实正确率。stamp 由秒和纳秒组成，来自最新一帧输入。内置 USB 节点使用电脑读到画面的时间，外部驱动使用它提供的时间。

**消防标牌**。消息是 vision_msgs/msg/Detection2DArray，里面可以有零个、一个或多个框。运行 `ros2 topic echo /fire_signs --once` 会显示较长的 pose 和 covariance，这个工程没有估计三维位置。真正需要的字段如下。

| 字段 | 含义 |
| --- | --- |
| header.stamp | 对应图像的时刻 |
| detections | 所有通过筛选的框，空列表表示这一帧没有检出 |
| 每个框的 results[0].hypothesis.class_id | 标牌类别，先检查 results 是否非空 |
| results[0].hypothesis.score | 单个框的分数 |
| bbox.center.position.x / y | 相对于原始图像左上角的中心坐标，向右、向下为正 |
| bbox.size_x / size_y | 框的宽和高，单位为像素 |

例如中心 (500,135)，宽 120、高 90，则左上角为 (440,90)，右下角为 (560,180)。像素坐标不能直接换成米。消防标牌的五个类别分别是 fire_hydrant 消火栓、extinguisher 灭火器、exit_sign 安全出口、alarm_button 手动报警按钮和 emergency_light 应急照明。

**关键区别**。no_door 是一次有效判断。消防空数组也是一次有效结果。两秒没有新消息时，读取器返回 None，意味着缺少新数据。把镜头拔掉时，业务程序应该显示暂不可用。

## 08 · 把结果接入自己的 Python 程序

推荐先保持终端 A 的 launch 运行。另一个终端加载环境后，运行[完整中文示例](../examples/read_topics.py)。

```bash
source /opt/ros/humble/setup.bash
source ~/ros2_ws/install/setup.bash
python3 ~/ros2_ws/src/my_vision_pkg/examples/read_topics.py
```

它只读取结果，不会再打开摄像头，也不重复加载模型。可以先改示例中的 process 函数，把 print 换成界面显示、写日志或记录巡检事件。下面是一个可以单独保存为 reader.py 的最小程序。

```python
import rclpy
from rclpy.executors import ExternalShutdownException
from my_vision_pkg.vision_reader import VisionReader

def main():
    rclpy.init()
    reader = VisionReader()
    try:
        def refresh():
            door, signs = reader.latest()
            if door is None:
                print("门状态暂不可用")
            else:
                state, confidence, stamp = door
                print("门", state, round(confidence, 3), "采集时刻", stamp)
            if signs is None:
                print("消防结果暂不可用")
            elif not signs:
                print("未检出标牌")
            else:
                for item in signs:
                    print(item["label"], item["score"], item["cx"], item["cy"])

        reader.create_timer(0.5, refresh)
        rclpy.spin(reader)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        reader.destroy_node()
        rclpy.try_shutdown()

if __name__ == "__main__":
    main()
```

**程序的执行顺序**

1. init 初始化 ROS 通信。VisionReader 创建两个订阅，开始等待门和标牌消息。
2. spin 让节点一直工作。收到新消息就调用 on_door 或 on_signs，更新各自的缓存。不要在 spin 后面写期望不断执行的业务代码。
3. create_timer 每隔 0.5 秒调用 refresh。latest 立即返回两个缓存，不会主动拍照。模型每秒可以更新多次，显示器只每秒刷新两次。同一条结果可能被读取多次。
4. 门的返回值是三元组或 None。标牌的返回值是字典列表或 None，字典有 label、score、cx、cy、width、height。每个话题单独计算接收时间，默认满 2 秒未更新就返回 None。
5. 退出时释放订阅和 ROS 资源。若自己的程序已经初始化 ROS，沿用已有的运行环境和执行器，避免在回调中再次调用 spin。

**已有自己的 ROS 节点怎么办**

假设你的巡检节点已经继承 rclpy.node.Node。把下面两条 create_subscription 放到其初始化函数中，把两个回调方法放到类里。下面给出完整的类定义，它由你已有的 main 创建和运行。

```python
from rclpy.node import Node
from std_msgs.msg import String
from vision_msgs.msg import Detection2DArray
from my_vision_pkg.vision_reader import parse_door, parse_signs

class Inspection(Node):
    def __init__(self):
        super().__init__("inspection")
        self.create_subscription(String, "/door_state", self.on_door, 1)
        self.create_subscription(Detection2DArray, "/fire_signs", self.on_fire, 1)

    def on_door(self, msg):
        state, score, stamp = parse_door(msg)
        self.get_logger().info(f"{stamp} {state} {score:.3f}")

    def on_fire(self, msg):
        boxes = parse_signs(msg)
        self.get_logger().info(f"{msg.header.stamp} {boxes}")
```

这个类按消息处理，不含超时计时器。业务上需要判断断流时，复用 VisionReader 或分别保存上一次接收的单调时钟时间。回调尽量短，数据库写入或网络请求耗时长时，让后台工作线程处理。

**两路结果不保证来自同一帧**。latest 只返回各自最近一次结果。需要在画面上叠加标牌框时，订阅原始图像并按 header.stamp 匹配消防原始消息。门 JSON 的 stamp 是参与投票的最新帧时间。若驱动一直重发同一张旧图，接收超时机制无法发现冻结，需要再检查采集时间是否前进。跨设备比较时间前要确认时钟一致。

## 09 · 直接从 OpenCV 或厂商 SDK 调用权重

如果只是想试模型，可以在安装了 OpenCV、NumPy 和 ONNX Runtime 的 Python 环境中直接运行[独立脚本](../examples/direct_camera.py)。这个方式不需要 ROS。先停止占用同一相机的其他程序。

```bash
cd ~/ros2_ws/src/my_vision_pkg
python3 examples/direct_camera.py --index 0
```

也可用已有录像代替相机，把文件名换成实际路径。

```bash
cd ~/ros2_ws/src/my_vision_pkg
python3 examples/direct_camera.py --video "$HOME/Videos/corridor.mp4"
```

如果厂商 SDK 已经解码出图像，可以在包根目录保存下面的模块，在每次回调时调用 inspect_frame(frame)。frame 必须是高 × 宽 × 3、uint8 的 BGR 数组。若 SDK 给的是 RGB，请先执行 `cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)`。较慢的推理可移到单独线程，只保留最新帧，避免阻塞相机。

```python
import logging
from pathlib import Path
from my_vision_pkg.model_wrapper import DoorModel, FireModel

models = Path(__file__).resolve().parent / "models"
log = logging.getLogger("inspection")
door = DoorModel(models / "door.onnx", log, allow_mock=False)
fire = FireModel(models / "fire.onnx", log, allow_mock=False)
if door.net is None or fire.net is None:
    raise RuntimeError("请检查模型和依赖")

def inspect_frame(frame):
    state, score = door.predict(frame)
    boxes = fire.predict(frame)
    return state, score, boxes
```

模型在循环外加载一次。这里给出单帧结果，不做投票、限频、断流保护或 ROS 发布。独立脚本则包含 5 帧投票和 10 Hz 限频，两模型顺序运行，前四次有效预测的门状态会显示 None。视频文件按录像的时间轴抽帧，处理速度取决于电脑。直接接口的每个框返回 `(label, score, (x1, y1, x2, y2))`，坐标是左上角和右下角，区别于 ROS 消息中的中心点与宽高。

## 10 · 一帧图像在程序里经历什么

**第一步，读图**。USB 节点用 OpenCV 取出像素，填写宽、高、每行字节数 step、颜色格式、时间戳和相机名称，再发给两个节点。外部相机驱动也可以直接完成这一步。node_common.py 根据 step 去掉每行可能存在的额外字节，把颜色整理成 BGR。图像格式错误时跳过该帧。

**第二步，判断门状态**。门节点最多每秒推理 10 次。比如摄像头发 30 张图，它通常只取其中一部分。模型把整张画面缩放为 224 × 224，再转成 RGB 浮点数并除以 255。YOLO11n-cls 输出四个分数，依次代表 closed、semi-open、open、no_door。取最大分数对应的状态。没有设置低分自动转无门的规则。低分可以在你的界面上另加“待复核”标记。

**第三步，连续观察五次**。例如刚才五个有效结果如下。

| 帧 | 单帧状态 | 单帧分数 | 节点发布 |
| --- | --- | ---: | --- |
| 1 | closed | 0.82 | 暂不发布 |
| 2 | no_door | 0.90 | 暂不发布 |
| 3 | no_door | 0.80 | 暂不发布 |
| 4 | open | 0.65 | 暂不发布 |
| 5 | no_door | 0.91 | no_door，0.87 |
| 6 | open | 0.77 | no_door，0.87 |

第 5 帧时有三票无门，平均分为 (0.90 + 0.80 + 0.91) / 3。第 6 帧到来时，最旧的 closed 被移出，窗口保留第 2 至第 6 帧。若票数为 2、2、1，选择两个并列第一的类别中最近出现的那个。实现采用相对多数，允许少于三票获胜。投票能减少短暂抖动，也会延迟状态变化。理想 10 Hz 下第一帧到第五帧相隔约 0.4 秒，实际还要加上启动、通信和计算时间。有效预测中断超过 2 秒，恢复时重新累计。

**第四步，另一条支路独立寻找标牌**。消防模型先把长边缩放到 640，短边用灰色补齐，避免拉伸。YOLO11n 同时预测类别和框。先丢掉分数低于 0.25 的候选，再把坐标还原到原图。同类框从高分到低分比较，重叠比例超过 0.45 时抑制重复的低分框。这里的重叠比例 IoU 等于两个框交集面积除以并集面积。不同类别不互相抑制。最后把每个框转换为中心、宽和高，打包发出。

## 11 · 按文件和参数理解工程

| 文件或目录 | 适合什么时候看 |
| --- | --- |
| package.xml、setup.py、setup.cfg、resource/ | 检查包名、依赖、命令入口和哪些文件会安装到工作空间 |
| launch/vision.launch.py | 想知道一条命令到底启动了哪些程序 |
| config/vision.yaml、config/trained.yaml | 修改模拟模式或实机模式的默认设置 |
| my_vision_pkg/scene.py | 查类别顺序、模拟图案和模拟判断规则 |
| my_vision_pkg/mock_image_publisher.py、usb_camera.py | 替换相机或调整图像发送 |
| my_vision_pkg/node_common.py | 查图像解码、订阅方式、错误处理和退出流程 |
| my_vision_pkg/model_wrapper.py | 看模型加载、输入尺寸、坐标恢复、投票和过滤 |
| my_vision_pkg/door_state_node.py、fire_sign_node.py | 看结果如何组成 ROS 消息 |
| my_vision_pkg/vision_reader.py、examples/ | 给自己的程序增加读取功能 |
| models/ | 两份 ONNX 权重、校验和、测试结果和许可 |
| training/ | 准备数据、训练、导出和评估。部署不需要运行 |
| test/ | 自动检查模型、消息、相机异常和读取器行为 |

工作空间里，src 放你编辑的源码，build 放构建过程文件，install 放 ROS 实际运行的副本，log 留下每次构建和测试日志。不要只改 install 中的配置，否则下次构建可能覆盖。可以复制一份配置到家目录，单独维护。

```bash
cp -n ~/ros2_ws/src/my_vision_pkg/config/trained.yaml ~/vision-local.yaml
nano ~/vision-local.yaml
ros2 launch my_vision_pkg vision.launch.py use_mock_camera:=false camera_index:=0 config_file:="$HOME/vision-local.yaml"
```

| 设置 | 默认值 | 修改效果 |
| --- | --- | --- |
| image_topic | /camera/image_raw | 启动时可覆盖 YAML，所有参与节点一起改 |
| output_topic | /door_state 或 /fire_signs | 在两个节点各自的参数下改，记得同步读取器 |
| model_path | package://my_vision_pkg/models/ 下对应文件 | 指向安装目录，也可用绝对路径 |
| max_hz | 10.0 | 可降低门推理频率减轻 CPU 负担，上限仍为 10 |
| vote_window | 5 | 正整数，改小反应更快，抖动可能更多 |
| vote_gap_sec | 2.0 | 超过该间隔后清空旧票，非正值关闭清空 |
| confidence_threshold | 0.25 | 仅用于消防。提高通常会减少误报，也可能漏检 |
| nms_threshold | 0.45 | 调低会更容易合并同类框，留意相邻标牌 |
| publish_hz | USB 15.0，模拟 10.0 | 定时读帧的目标频率，不保证相机实际帧率 |
| frame_id | USB 为 usb_camera | 标记图像来源，不能用来切换设备 |

本版在节点启动时读取配置。修改后重启节点。保留 YAML 的缩进和数值类型，例如频率写成 8.0，窗口写成 5。若输出改成 /front/door 和 /front/signs，可这样启动结果读取器。

```bash
ros2 run my_vision_pkg vision_reader --ros-args -p door_topic:=/front/door -p fire_topic:=/front/signs -p timeout_sec:=2.0
```

演示模式缺少模型时会打出 MOCK 警告并使用规则模拟。真实模式由 launch 强制关闭模拟降级。模型加载失败时对应节点记录错误并停止输出，另一个模型可以继续工作。推理过程中单帧异常会被跳过，同一节点的错误日志最多约每 5 秒一次。修好权重或依赖后需要重启。

## 12 · 权重如何得到，怎样理解测试成绩

两项任务独立训练。门任务回答整幅画面更像哪一种情况，所以使用 YOLO11n-cls 分类模型。消防任务还需要知道有几处标牌、分别在哪里，所以使用 YOLO11n 检测模型。选用小型 nano 版本是为了方便先在 CPU 上验证。ONNX 是导出的推理模型文件，运行它无需在终端上重新训练。实际机器狗的处理器、功耗、速度和相机视角还需要单独验证。

**新增无门类**。原三类的编号 0、1、2 不变，末尾添加编号 3。旧的三输出 ONNX 不能单靠修改类别表升级，本版重新训练了四输出模型。新模型来自 [DeepDoors2](https://github.com/gasparramoa/DeepDoors2) 的真实门照片。先按原有划分去重，再根据标注圈出所有门，向外多留 14 像素，选取不含已标注门的背景区域。保留短边至少 128 像素的裁片，限制长宽比例，缩放并去重。最后用四类数据微调 14 轮，在验证集上选权重，导出后再用 CPU 评估。

| 门分类数据 | 有门整图 | 无门背景裁片 | 合计 |
| --- | ---: | ---: | ---: |
| 训练，模型从中学习 | 2311 | 900 | 3211 |
| 验证，用于选择权重 | 285 | 100 | 385 |
| 测试，用于最后检查 | 300 | 100 | 400 |

在 400 个测试样本中，单帧判断正确 381 个，准确率 95.25%。每种状态有 100 个样本。关门判对 98 个，半开和全开各判对 92 个，无门判对 99 个。1 个无门裁片被误报为关门，1 个全开样本被误判为无门。半开有 7 个被判为全开，全开有 6 个被判为半开。

**这些成绩的适用范围有限**。背景裁片与有门照片可能共用同一底图，测试中也可能出现和训练时相似的门。无门裁片与机器狗看到的一整面玻璃墙、走廊、楼梯或空房间差别很大。摄像头被遮住、画面模糊或曝光异常时，分类模型仍会从四个状态中选一个。多扇门同框时只给出一个结果，不能指出哪扇门开着。

消防模型沿用上一版，使用中文文字和图案合成标牌，训练 770 张、验证 120 张、测试 170 张。测试中正确检出 293 个、误报 8 个、漏检 1 个。精确率 97.34% 表示报出的框里有多少正确，召回率 99.66% 表示实际标注目标里有多少被找到。训练和测试使用相似的绘制规则，真实中国消防标牌的准确率仍未知。识别到“灭火器”标牌也无法确认现场有灭火器或器材可用。

Windows PC 单帧 CPU 测试中，门模型耗时中位数 6.40 毫秒，消防模型 44.97 毫秒。这些计时含图像处理，不含读盘、相机、通信、等待投票或业务显示。完整数据见[模型说明](../models/README.md)、[训练步骤](../training/README.md)和[门评估记录](../training/door_eval.json)。

## 13 · 遇到问题按数据流排查

先看有没有图，再看模型有没有加载，最后看结果有没有被你的程序收到。先停掉多个重复启动的 launch，避免把不同来源的结果混在一起。

| 现象 | 检查方法与处理 |
| --- | --- |
| ros2 命令不存在 | 检查是否安装 Humble，执行第 3 节的两条 source 命令 |
| 找不到包或节点 | 在工作空间运行 `colcon list`，确认能找到包。检查 `ros2 pkg prefix my_vision_pkg` 指向本次构建的位置 |
| 新命令出现 StopIteration | 检查是否仍有旧版安装信息。按第 3 节备份本包的 build、install 子目录后重新构建 |
| USB 提示 unavailable | 检查编号、设备权限和占用情况。执行 `id` 和 `ls -l /dev/video0`，按实际设备权限处理 |
| 有图像话题却没有图 | `ros2 topic info /camera/image_raw -v` 看是否有发布者，再测 hz。话题存在也可能只有订阅者 |
| 有图但提示 Unsupported image encoding | 检查消息类型和 encoding，使用彩色原图，参见第 6 节 |
| 一直出现 MOCK | 检查是否忘记 use_mock_camera:=false，确认停止了演示进程，查看模型路径和日志 |
| 出现 Output disabled | 查看错误中的实际文件名。校验模型，在同一个终端检查 cv2 和 onnxruntime 后重启 |
| 出现 Expected 4 finite door scores | 旧模型、错误的 ONNX 或输出异常。同步更新模型和程序，重新构建 |
| 有消防结果但没有门结果 | 等待五个有效帧，检查门节点日志。输入间隔超过投票重置时间可能一直无法填满窗口 |
| 消防结果始终是 [] | 消息已送达。检查标牌大小、反光和阈值，比较真实图片与合成训练图的差异 |
| 图像或结果延迟持续增大 | 先检查相机驱动缓冲、网络和 CPU 负载，降低图像分辨率或频率，避免订阅回调长时间阻塞 |
| 跨电脑看不到话题 | 两端检查 ROS_DOMAIN_ID、ROS_LOCALHOST_ONLY、网络和发现配置。Windows 临时脚本默认只在本机通信 |

下面的命令能检查运行中的配置和消息定义。实际话题名变更后请同步替换。

```bash
ros2 node list
ros2 node info /door_state_node
ros2 param get /door_state_node model_path
ros2 param get /door_state_node allow_mock
ros2 param get /fire_sign_node confidence_threshold
ros2 topic info /door_state -v
ros2 topic info /fire_signs -v
ros2 interface show vision_msgs/msg/Detection2DArray
ros2 interface show vision_msgs/msg/Detection2D
```

## 14 · 上机前怎样验收

先在 PC 上运行自动测试。测试能发现接口和代码回归，不能证明相机、机器狗或实际场地的识别效果。

```bash
source /opt/ros/humble/setup.bash
cd ~/ros2_ws
source install/setup.bash
colcon test --packages-select my_vision_pkg --event-handlers console_direct+
colcon test-result --verbose
```

**实机检查清单**

1. 让平台保持静止。确认真实相机启动时没有模拟节点，图像来源唯一，三个模型均成功加载。保存相机编号、分辨率、安装高度和俯仰角。
2. 依次拍摄关闭、半开、全开、无门。每个场景保持数秒，记录状态、置信度和切换等待时间。特别检查玻璃门、门框、柜门、电梯、走廊尽头、空墙和多扇门。
3. 逐类拍摄真实中文消防标牌，保留有普通红绿广告牌、无消防标牌的对照组。核对类别和框位置。分开记录漏检与误报。
4. 停止相机发送，确认结果变为暂不可用。恢复输入，确认门节点重新积累五帧。检查旧画面是否冻结或反复发送。
5. 测试不同距离、斜视角、逆光、夜间和运动模糊。用实际输入与输出频率、画面时间戳到结果到达的延迟、CPU 占用和长时间温度判断设备能否带动。
6. 按楼栋、拍摄日期或巡检路线隔离训练与测试素材。同一段视频的相邻帧留在同一组。补充独立拍摄的真实无门整图和五类中国标牌后，重训并在未参与调参的地点复测。

建议每条记录保存地点代号、拍摄批次、图像时间、真实标签、预测、分数、框和错误原因。保留能复现问题的片段时遵守现场拍摄和隐私要求。当前工程只发布视觉结果，不输出速度、转向或其他运动指令。
