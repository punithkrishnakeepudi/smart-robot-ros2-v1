from setuptools import find_packages, setup

package_name = 'funny_llm'

setup(
    name=package_name,
    version='0.0.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
    ],
    package_data={
        'funny_llm': ['prompt.json'],
    },
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='punith',
    maintainer_email='punithkrishna147@gmail.com',
    description='TODO: Package description',
    license='TODO: License declaration',
    extras_require={
        'test': [
            'pytest',
        ],
    },
    entry_points={
        'console_scripts': [
            'llm_node = funny_llm.llm_node:main'
        ],
    },
)
