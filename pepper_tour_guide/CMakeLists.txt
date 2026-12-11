cmake_minimum_required(VERSION 3.0.2)
project(pepper_tour_guide)

find_package(catkin REQUIRED)
catkin_python_setup()
catkin_package()

catkin_install_python(PROGRAMS
  scripts/pepper_tour.py
  scripts/sim_tour.py
  scripts/camera_captioner.py
  scripts/agent_tour.py
  DESTINATION ${CATKIN_PACKAGE_BIN_DESTINATION}
)

install(DIRECTORY assets config context launch
  DESTINATION ${CATKIN_PACKAGE_SHARE_DESTINATION}
)
