"""Start AFTER ros2 launch. No second camera and no extra model instances."""
import rclpy
from rclpy.executors import ExternalShutdownException

from my_vision_pkg.vision_reader import VisionReader


def main():
    rclpy.init()
    reader = VisionReader()

    def process():
        door, signs = reader.latest()
        for icon in reader.latest_icons() or []:
            print('图标', icon['group'], icon['label'], round(icon['score'], 3))
        if door is None:
            print('门状态暂不可用')
        else:
            state, score, stamp = door
            meaning = {'closed': '关闭', 'semi-open': '半开',
                       'open': '全开', 'no_door': '未看到门'}
            print(f"图像时间 {stamp['sec']}.{stamp['nanosec']:09d} "
                  f"门状态 {meaning[state]}  置信度 {score:.3f}")
        if signs is None:
            print('消防结果暂不可用')
        elif not signs:
            print('这一帧没有检出标牌')
        else:
            for item in signs:
                print(item['label'], round(item['score'], 3),
                      '中心', item['cx'], item['cy'], '宽高', item['width'], item['height'])

    reader.create_timer(0.5, process)
    try:
        rclpy.spin(reader)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        reader.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
