from catkin_pkg.python_setup import generate_distutils_setup
from setuptools import setup

setup(**generate_distutils_setup(packages=["pepper_tour_guide"], package_dir={"": "src"}))
