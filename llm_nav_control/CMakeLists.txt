cmake_minimum_required(VERSION 3.0.2)
project(llm_nav_control)

find_package(catkin REQUIRED)
catkin_package()

catkin_install_python(PROGRAMS
  scripts/command_server.py
  scripts/nav_controller.py
  DESTINATION ${CATKIN_PACKAGE_BIN_DESTINATION}
)

install(DIRECTORY config launch static templates
  DESTINATION ${CATKIN_PACKAGE_SHARE_DESTINATION}
)
