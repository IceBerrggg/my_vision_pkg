from setuptools import setup

name = 'my_vision_pkg'
share = 'share/' + name

setup(
    name=name,
    version='0.1.0',
    packages=[name],
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + name]),
        (share, ['package.xml', 'README.md', 'requirements.txt']),
        (share + '/config', ['config/vision.yaml']),
        (share + '/launch', ['launch/vision.launch.py']),
    ],
    install_requires=['setuptools', 'numpy'],
    zip_safe=False,
    maintainer='Vision Maintainer',
    maintainer_email='maintainer@example.com',
    description='CPU door classification and fire sign detection with a synthetic camera.',
    license='Apache-2.0',
    extras_require={'test': ['pytest']},
    entry_points={
        'console_scripts': [
            'door_state_node = my_vision_pkg.door_state_node:main',
            'fire_sign_node = my_vision_pkg.fire_sign_node:main',
            'mock_image_publisher = my_vision_pkg.mock_image_publisher:main',
        ],
    },
)
