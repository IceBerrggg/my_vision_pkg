# v0.4.0 实验权重

用于相机联调与采样评估，尚未在目标机器狗、目标建筑或真实中国消防标志上验收。输出不应直接用于通行、消防合规或应急决策。

## 模型和数据

**新增图标**。icons.onnx 是独立训练的轻量卷积分类网络，RGB 64×64，按 0 到 1 归一化。按顺序输出 fire_call_point、fire_alarm、fire_alarm_telephone、fire_telephone、exit_sign、slide_door、other 七个概率。共用 8 个参考图标，训练 3220 个样本，同源增强验证 700 个，ONNX 分类正确 694 个。6 个合成干扰样本被误分类。没有独立现场测试，不能代表整图检测效果。参见 [数据与限制](../docs/field.md) 和 [混淆矩阵](../training/icons_eval.json)。

**沿用 v0.3 的门模型和 v0.2 的消防模型**。两个模型从 [Ultralytics YOLO11](https://docs.ultralytics.com/models/yolo11/) 的 nano 预训练模型独立微调，固定 batch 1、FP32、ONNX opset 12。权重随包安装，校验见 [SHA256SUMS](SHA256SUMS)。原始数据、预训练文件和优化器状态不随包分发。

**门**。YOLO11n-cls，224×224，训练 14 轮，按验证集选权重。使用 [DeepDoors2](https://github.com/gasparramoa/DeepDoors2) 的 [Dataset Ninja 版本](https://datasetninja.com/deep-doors2)，沿用 RGB 的 train、val、test 划分。三个有门类别使用整图标签，按缩放后像素去掉 104 张重复图，剩余 2,311 / 285 / 300 张。第四类 no_door 使用分割标注避开所有已标注的门并留 14 像素余量，在各自划分内裁取 900 / 100 / 100 张背景，合计 3,211 / 385 / 400 张。不使用深度图。背景可能与有门样本来自同一张底图，缺少独立采集的无门全景。不同划分仍可能包含相同门或相似视角，未验证跨楼宇泛化。

数据引用：Ramôa, Lopes, Alexandre & Mogo, [Real-time 2D–3D door detection and state classification on a low-power device](https://doi.org/10.1007/s42452-021-04588-3), SN Applied Sciences 3 (2021)。使用 Dataset Ninja 的 DeepDoors2 格式转换及可视化工具。数据来源标为公开可用，请沿用原作者的数据使用条件。

**消防**。YOLO11n，训练 16 轮，训练边长 480，推理边长 640，输出 [1,9,8400]，分类和框回归共用检测头。用不同划分的真实门照片做背景，合成中文文字、图案及干扰标牌，训练 / 验证 / 测试为 770 / 120 / 170 张。目标是标牌，类别依次为消火栓、灭火器、安全出口、手动报警按钮、应急照明。图案是简化示意，未按国标认证，不能据此判断器材或灯具本体、数量、功能状态。训练和测试共享绘制规则，测试使用不同字体、背景和尺寸范围。字体文件和原始图片不随项目发布。

## CPU 测试

以下为实际导出文件通过本包预处理和后处理的单帧结果。门识别未作五帧投票。运行环境为 Windows PC 上的 ONNX Runtime CPU，2 个算子内线程，计时含预处理和后处理，不含读盘或 ROS 通信。机器狗延迟须在目标设备测量。

| 模型 | 测试结果 | 中位延迟 | P95 |
|---|---|---:|---:|
| 门 | 381 / 400，准确率 95.25% | 6.40 ms | 8.29 ms |
| 消防（合成） | TP 293、FP 8、FN 1，精确率 97.34%，召回率 99.66% | 44.97 ms | 58.16 ms |

门混淆矩阵，行表示真实状态，列表示预测状态。

| 真实状态 | closed | semi-open | open | no_door |
|---|---:|---:|---:|---:|
| closed | 98 | 0 | 2 | 0 |
| semi-open | 1 | 92 | 7 | 0 |
| open | 1 | 6 | 92 | 1 |
| no_door | 1 | 0 | 0 | 99 |

消防采用置信度 0.25、同类 NMS 0.45、同类 IoU ≥ 0.5 一对一匹配。25 张无目标图片中有 1 张误报。

| 类别 | 标注数 | 检出正确 | 误报 |
|---|---:|---:|---:|
| fire_hydrant | 64 | 64 | 2 |
| extinguisher | 56 | 56 | 2 |
| exit_sign | 60 | 60 | 0 |
| alarm_button | 57 | 56 | 0 |
| emergency_light | 57 | 57 | 4 |

## 实机限制

门模型对整幅图给一个状态，无法定位门或区分多扇门。no_door 表示未见门，不能用来判断通行。消防优先补采真实中文标牌、暗光反光、遮挡、小目标、低机位斜视和无标志负样本。按楼栋和拍摄批次划分数据，避免相邻视频帧跨集合。独立实地评估后再决定部署。

## 来源和许可

本目录的门和五类消防微调权重基于 Ultralytics 8.3.253，按 [AGPL-3.0](LICENSE) 分发。训练代码、原始模型地址、日志和评估方法见 [training](../training/)。原有 ROS 代码沿用 Apache-2.0。请在闭源集成前核查 [Ultralytics 授权说明](https://www.ultralytics.com/license)。
