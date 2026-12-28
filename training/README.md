# 独立训练记录

## v0.4.0 新增参考图标分类

在本目录用下面的独立训练环境执行 `python train_icons.py` 可重训 64 像素七输出 CNN，并覆盖 ../models/icons.onnx 和 icons_eval.json。icons 下 8 个参考 ROI 已准备好，需要从原始两张表重新提取时执行 `python extract_icons.py 红表.jpeg 绿表.jpeg`。训练和验证都使用相同图标，随机种子分别为 435 和 901。透视、亮度、色彩、噪声和模糊增强，other 用随机红绿底和白线、色块、数字。AdamW，16 轮，每批 96。权重变更后重算下方的三份摘要。现场门素材导入另见 [现场手册](../docs/field.md)。

## 原门和标牌训练流程

本目录不安装进 ROS。训练和导出脚本与模型采用 [AGPL-3.0](../models/LICENSE)。训练使用 RTX 3070 Laptop、Python 3.11、CUDA 12.6 版 PyTorch 2.7.1 和 torchvision 0.22.1。单独创建训练环境，勿在 ROS 运行环境内安装训练依赖。

在本目录放入下列公开文件，按列出的名称保存。

* [Dataset Ninja 的 DeepDoors2 完整 TAR](https://datasetninja.com/deep-doors2) 保存为 deepdoors.tar，SHA256 为 eab5cd349b2817010261705108c041738965757e18aeb95e806d7b31c81a5dcf。
* [yolo11n-cls.pt](https://github.com/ultralytics/assets/releases/download/v8.4.0/yolo11n-cls.pt)，SHA256 为 c62d41bf9625777760018bf914d2e6cd472420ccd01706d97a61cb6c82502bd7。
* [yolo11n.pt](https://huggingface.co/Ultralytics/YOLO11/resolve/main/yolo11n.pt)，SHA256 为 0ebbc80d4a7680d14987a577cd21342b65ecfd94632bd9a8da63ae6417644ee1。

以下命令在独立环境和新的工作副本中运行。导出会替换工作副本的权重，评估会更新 JSON。合成器在 Windows 上默认用微软雅黑粗体、黑体和微软雅黑，其他系统请设置环境变量 CN_FONTS，值为三个可用中文字体路径，用英文分号分隔，末项留给测试集。使用其他字体会改变生成的数据。数据准备和生成用 Pillow 及固定随机种子，GPU 训练和导出时间戳可能造成差异。

```bash
python -m pip install torch==2.7.1 torchvision==0.22.1 --index-url https://download.pytorch.org/whl/cu126
python -m pip install ultralytics==8.3.253 numpy==1.26.4 opencv-python==4.11.0.86 onnx==1.18.0 onnxslim==0.1.101 onnxruntime==1.32.0 pillow==11.3.0
python prepare.py
python add_backgrounds.py
python make_signs.py
python fit.py door
python fit.py fire
python export_models.py door ../models
python export_models.py fire ../models
python evaluate.py door ..
python evaluate.py fire ..
(cd ../models && sha256sum door.onnx fire.onnx icons.onnx > SHA256SUMS)
```

v0.3.0 仅更新门模型。add_backgrounds.py 在原有划分内部，从所有标注门外侧裁取真实背景，另建 square4 目录。分类训练输出在 runs/door4，检测训练输出在 runs/fire。门权重和每轮日志来自本版，消防权重和日志沿用 v0.2.0。door.csv、fire.csv 为训练和验证日志，door_eval.json、fire_eval.json 为 CPU 单帧测试记录。检测 CSV 的 mAP 在合成验证集上计算，最终测试采用 [模型说明](../models/) 的固定阈值统计。
