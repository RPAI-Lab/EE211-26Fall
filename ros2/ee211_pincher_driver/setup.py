from setuptools import setup

package_name = 'ee211_pincher_driver'
share = f'share/{package_name}'

setup(
    name=package_name,
    version='0.1.0',
    packages=[package_name],
    data_files=[
        ('share/ament_index/resource_index/packages', [f'resource/{package_name}']),
        (share, ['package.xml', 'README.md', 'LICENSE']),
        (f'{share}/config', ['config/calibration.template.yaml']),
        (f'{share}/launch', ['launch/bringup.launch.py']),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='EE211 Course Staff',
    maintainer_email='12012324@mail.sustech.edu.cn',
    description='Direct AX-12A hardware driver for the EE211 PhantomX Pincher.',
    license='MIT',
    entry_points={
        'console_scripts': [
            'pincher_driver = ee211_pincher_driver.node:main',
            'pincher_example = ee211_pincher_driver.example:main',
        ],
    },
)
